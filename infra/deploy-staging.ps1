param(
    [switch]$Execute,
    [switch]$AllowRoot
)

$ErrorActionPreference = 'Stop'
$Profile = 'blanket-run-staging'
$Region = 'ap-south-2'
$MainStack = 'blanket-run-staging'
$GitHubRepository = 'suchir7/Blanket-Run-'
$GitHubPagesEndpoint = 'repos/suchir7/Blanket-Run-/pages'
$FrontendOrigin = 'https://suchir7.github.io'
$FrontendUrl = 'https://suchir7.github.io/Blanket-Run-/'
$GitHubVariableNames = @('VITE_API_URL', 'VITE_COGNITO_REGION', 'VITE_COGNITO_USER_POOL_ID', 'VITE_COGNITO_CLIENT_ID')
$RepositoryRoot = Split-Path -Parent $PSScriptRoot

function Invoke-AwsCli {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)
    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $output = & aws @Arguments --no-cli-pager 2>&1
        $exitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    if ($exitCode -ne 0) {
        throw "AWS CLI failed ($exitCode): $($output -join [Environment]::NewLine)"
    }
    return $output
}

function Invoke-AwsJson {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)
    $output = Invoke-AwsCli $Arguments
    return (($output -join [Environment]::NewLine) | ConvertFrom-Json)
}

function Invoke-GhCli {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)
    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $output = & gh @Arguments 2>&1
        $exitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    if ($exitCode -ne 0) {
        throw "GitHub CLI failed ($exitCode): $($output -join [Environment]::NewLine)"
    }
    return $output
}

function Invoke-GhJson {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)
    $output = Invoke-GhCli $Arguments
    return (($output -join [Environment]::NewLine) | ConvertFrom-Json)
}

function Test-StackExists {
    param([string]$Name, [string]$StackRegion)
    $query = "StackSummaries[?StackName=='$Name' && StackStatus!='DELETE_COMPLETE'].StackName"
    $result = Invoke-AwsJson @(
        'cloudformation', 'list-stacks', '--profile', $Profile,
        '--region', $StackRegion, '--query', $query, '--output', 'json'
    )
    return @($result).Count -gt 0
}

function Empty-StackBuckets {
    param([string]$Name, [string]$StackRegion)
    if (-not (Test-StackExists $Name $StackRegion)) { return }
    $buckets = Invoke-AwsJson @(
        'cloudformation', 'list-stack-resources', '--stack-name', $Name,
        '--profile', $Profile, '--region', $StackRegion,
        '--query', "StackResourceSummaries[?ResourceType=='AWS::S3::Bucket' && ResourceStatus!='DELETE_COMPLETE'].PhysicalResourceId",
        '--output', 'json'
    )
    foreach ($bucket in @($buckets)) {
        if ($bucket) {
            Invoke-AwsCli @('s3', 'rm', "s3://$bucket", '--recursive', '--profile', $Profile, '--region', $StackRegion) | Out-Null
        }
    }
}

function Remove-StackIfPresent {
    param([string]$Name, [string]$StackRegion)
    if (Test-StackExists $Name $StackRegion) {
        Invoke-AwsCli @('cloudformation', 'delete-stack', '--stack-name', $Name, '--profile', $Profile, '--region', $StackRegion) | Out-Null
        Invoke-AwsCli @('cloudformation', 'wait', 'stack-delete-complete', '--stack-name', $Name, '--profile', $Profile, '--region', $StackRegion) | Out-Null
    }
}

function Get-StackOutput {
    param([string]$Name, [string]$StackRegion, [string]$OutputKey)
    $result = Invoke-AwsJson @(
        'cloudformation', 'describe-stacks', '--stack-name', $Name,
        '--profile', $Profile, '--region', $StackRegion,
        '--query', 'Stacks[0].Outputs', '--output', 'json'
    )
    $output = @($result | Where-Object { $_.OutputKey -eq $OutputKey } | Select-Object -First 1)
    if ($output.Count -ne 1 -or -not $output[0].OutputValue) {
        throw "Stack output '$OutputKey' was not found on '$Name'."
    }
    return $output[0].OutputValue
}

if (-not $Execute) {
    Write-Output 'Dry run only. This script creates AWS resources only when run with -Execute and the confirmation phrase DEPLOY.'
    Write-Output 'When using the AWS root identity, deployment also requires the explicit -AllowRoot switch.'
    Write-Output 'Plan: GitHub Pages HTTPS frontend with a Hyderabad API Gateway HTTP API, Cognito, Lambda, and provisioned DynamoDB.'
    Write-Output 'The HTTP API has a 1M requests/month free allowance for eligible accounts; Hyderabad excess requests are currently $1.05 per million, before data transfer.'
    Write-Output 'No CloudFront, EC2, email verification, SMS, custom domains, NAT, paid AI, or long-retention logs.'
    return
}

$identity = Invoke-AwsJson @('sts', 'get-caller-identity', '--profile', $Profile, '--region', $Region, '--output', 'json')
$isRoot = $identity.Arn -match '^arn:[^:]+:iam::\d+:root$'
if ($isRoot -and -not $AllowRoot) {
    throw 'Refusing to deploy with the AWS root identity unless -AllowRoot is explicitly supplied.'
}
if ($isRoot) {
    Write-Warning 'Deploying with root credentials as explicitly authorized. Keep the Free plan active and do not enter any upgrade flow.'
}
$accountPlan = Invoke-AwsJson @('freetier', 'get-account-plan-state', '--profile', $Profile, '--region', $Region, '--output', 'json')
if ($accountPlan.accountPlanType -ne 'FREE' -or $accountPlan.accountPlanStatus -ne 'ACTIVE') {
    throw "AWS Free plan must be active. Current state: $($accountPlan.accountPlanType)/$($accountPlan.accountPlanStatus)."
}
Write-Output "Authenticated AWS account $($identity.Account); Free plan expires $($accountPlan.accountPlanExpirationDate)."

if (Test-StackExists $MainStack $Region) {
    throw 'A stack with the staging name already exists. Inspect it before deploying; this script will not update an existing environment.'
}

$workflowList = Invoke-GhJson @('workflow', 'list', '--repo', $GitHubRepository, '--json', 'path,state')
$matchingWorkflows = @($workflowList | Where-Object { $_.path -eq '.github/workflows/deploy-pages.yml' -and $_.state -eq 'active' })
if ($matchingWorkflows.Count -eq 0) {
    throw "Push .github/workflows/deploy-pages.yml to the default branch of $GitHubRepository before deploying."
}
$repositoryVariables = Invoke-GhJson @('variable', 'list', '--repo', $GitHubRepository, '--json', 'name')
$conflictingVariables = @($repositoryVariables | Where-Object { $_.name -in $GitHubVariableNames })
if ($conflictingVariables.Count -gt 0) {
    throw "Repository variables already exist ($($conflictingVariables.name -join ', ')); inspect them before deployment."
}

$pagesResult = & gh api $GitHubPagesEndpoint 2>&1
$pagesExitCode = $LASTEXITCODE
$pagesSiteAlreadyEnabled = $pagesExitCode -eq 0
$pagesJson = $pagesResult -join ''
if ($pagesExitCode -ne 0 -and ($pagesResult -join ' ') -notmatch 'Not Found|404') {
    throw "Could not inspect GitHub Pages settings: $($pagesResult -join [Environment]::NewLine)"
}
if ($pagesSiteAlreadyEnabled -and $pagesJson -notmatch '"build_type"\s*:\s*"workflow"') {
    throw 'GitHub Pages is already enabled with a different publishing source; inspect the repository settings before deployment.'
}

$confirmation = Read-Host 'This deploys the reviewed temporary staging stack. Type DEPLOY to proceed'
if ($confirmation -cne 'DEPLOY') {
    throw 'Deployment cancelled; no AWS resources were created.'
}

$packageRoot = Join-Path $env:TEMP ('blanket-run-api-' + [guid]::NewGuid().ToString('N'))
$packageZip = Join-Path $env:TEMP ('blanket-run-api-' + [guid]::NewGuid().ToString('N') + '.zip')
$mainStackCreated = $false
$pagesSiteCreated = $false
$createdVariables = @()

try {
    New-Item -ItemType Directory -Path $packageRoot | Out-Null
    $requirements = Join-Path $RepositoryRoot 'backend\requirements-aws.txt'
    & python -m pip install --platform manylinux2014_x86_64 --only-binary=:all: --implementation cp --python-version 3.12 --target $packageRoot -r $requirements
    if ($LASTEXITCODE -ne 0) { throw 'Could not build the Python 3.12 Lambda package.' }
    foreach ($file in @('app.py', 'aws_runtime.py', 'presignup.py')) {
        Copy-Item (Join-Path $RepositoryRoot "backend\$file") $packageRoot
    }
    Compress-Archive -Path (Join-Path $packageRoot '*') -DestinationPath $packageZip

    $mainStackCreated = $true
    Invoke-AwsCli @(
        'cloudformation', 'deploy', '--template-file', (Join-Path $PSScriptRoot 'staging.yaml'),
        '--stack-name', $MainStack, '--parameter-overrides',
        "FrontendOrigin=$FrontendOrigin", 'BackendCodeKey=NONE',
        '--capabilities', 'CAPABILITY_IAM', '--profile', $Profile, '--region', $Region
    ) | Out-Null

    $bucket = Get-StackOutput $MainStack $Region 'DeploymentBucketName'
    Invoke-AwsCli @(
        's3', 'cp', $packageZip, "s3://$bucket/deployment/backend.zip",
        '--profile', $Profile, '--region', $Region
    ) | Out-Null
    Invoke-AwsCli @(
        'cloudformation', 'deploy', '--template-file', (Join-Path $PSScriptRoot 'staging.yaml'),
        '--stack-name', $MainStack, '--parameter-overrides',
        "FrontendOrigin=$FrontendOrigin", 'BackendCodeKey=deployment/backend.zip',
        '--capabilities', 'CAPABILITY_IAM', '--profile', $Profile, '--region', $Region
    ) | Out-Null

    $apiEndpoint = Get-StackOutput $MainStack $Region 'ApiGatewayEndpoint'
    $poolId = Get-StackOutput $MainStack $Region 'UserPoolId'
    $clientId = Get-StackOutput $MainStack $Region 'UserPoolClientId'
    $variables = @{
        VITE_API_URL = $apiEndpoint
        VITE_COGNITO_REGION = $Region
        VITE_COGNITO_USER_POOL_ID = $poolId
        VITE_COGNITO_CLIENT_ID = $clientId
    }
    foreach ($name in $GitHubVariableNames) {
        Invoke-GhCli @('variable', 'set', $name, '--repo', $GitHubRepository, '--body', $variables[$name]) | Out-Null
        $createdVariables += $name
    }
    if (-not $pagesSiteAlreadyEnabled) {
        Invoke-GhCli @('api', '--method', 'POST', $GitHubPagesEndpoint, '--field', 'build_type=workflow') | Out-Null
        $pagesSiteCreated = $true
    }
    elseif (($pagesResult -join '') -notmatch '"build_type"\s*:\s*"workflow"') {
        Invoke-GhCli @('api', '--method', 'PUT', $GitHubPagesEndpoint, '--field', 'build_type=workflow') | Out-Null
    }

    $workflowTriggeredAt = (Get-Date).ToUniversalTime()
    Invoke-GhCli @('workflow', 'run', 'deploy-pages.yml', '--repo', $GitHubRepository, '--ref', 'main') | Out-Null
    $deadline = (Get-Date).AddMinutes(10)
    $run = $null
    do {
        Start-Sleep -Seconds 10
        $runs = Invoke-GhJson @(
            'run', 'list', '--workflow', 'deploy-pages.yml', '--repo', $GitHubRepository,
            '--branch', 'main', '--limit', '5', '--json', 'databaseId,status,conclusion,url,createdAt'
        )
        $run = @($runs | Where-Object { ([datetime]$_.createdAt).ToUniversalTime() -ge $workflowTriggeredAt } | Select-Object -First 1)
    } while ((-not $run -or $run.status -ne 'completed') -and (Get-Date) -lt $deadline)
    if (-not $run -or $run.status -ne 'completed' -or $run.conclusion -ne 'success') {
        if ($run) { Write-Warning "GitHub Pages workflow: $($run.url) ($($run.status)/$($run.conclusion))" }
        throw 'GitHub Pages deployment did not complete successfully within 10 minutes.'
    }

    Write-Output "Staging site: $FrontendUrl"
    Write-Output "Backend API: $apiEndpoint"
    Write-Output "Create the first coordinator with backend\bootstrap_admin.py; no password is stored in this repository."
}
catch {
    $deploymentError = $_
    $cleanupErrors = @()
    try {
        if ($mainStackCreated -and (Test-StackExists $MainStack $Region)) {
            try {
                $events = Invoke-AwsJson @(
                    'cloudformation', 'describe-stack-events', '--stack-name', $MainStack,
                    '--profile', $Profile, '--region', $Region, '--output', 'json'
                )
                foreach ($event in @($events.StackEvents | Where-Object {
                    $_.ResourceStatus -like '*_FAILED'
                })) {
                    Write-Warning "$($event.LogicalResourceId) $($event.ResourceStatus): $($event.ResourceStatusReason)"
                }
            }
            catch {
                Write-Warning "Could not read failed stack events before cleanup: $_"
            }
        }
        if ($mainStackCreated) {
            Empty-StackBuckets $MainStack $Region
            Remove-StackIfPresent $MainStack $Region
        }
    }
    catch {
        $cleanupErrors += "AWS cleanup failed: $_"
    }
    try {
        foreach ($name in $createdVariables) {
            Invoke-GhCli @('variable', 'delete', $name, '--repo', $GitHubRepository) | Out-Null
        }
        if ($pagesSiteCreated) {
            Invoke-GhCli @('api', '--method', 'DELETE', $GitHubPagesEndpoint) | Out-Null
        }
    }
    catch {
        $cleanupErrors += "GitHub Pages cleanup failed: $_"
    }
    if ($cleanupErrors.Count -gt 0) {
        throw "Deployment failed: $deploymentError Automatic cleanup errors: $($cleanupErrors -join '; ')"
    }
    throw $deploymentError
}
finally {
    if (Test-Path -LiteralPath $packageZip) {
        Remove-Item -LiteralPath $packageZip -Force
    }
    if (Test-Path -LiteralPath $packageRoot) {
        Remove-Item -LiteralPath $packageRoot -Recurse -Force
    }
}
