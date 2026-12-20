param(
    [switch]$Execute,
    [switch]$AllowRoot
)

$ErrorActionPreference = 'Stop'
$Profile = 'blanket-run-staging'
$Region = 'ap-south-2'
$PlanRegion = 'us-east-1'
$MainStack = 'blanket-run-staging'
$WafStack = 'blanket-run-staging-waf'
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

function Cancel-FreeSubscription {
    param([string]$SubscriptionArn)
    if (-not $SubscriptionArn) { return }
    $details = Invoke-AwsJson @(
        'pricing-plan-manager', 'get-subscription', '--arn', $SubscriptionArn,
        '--profile', $Profile, '--region', $PlanRegion, '--output', 'json'
    )
    $subscription = $details.subscription
    if ($subscription.planTier -ne 'FREE') {
        throw "Refusing to cancel non-free CloudFront plan '$($subscription.planTier)'."
    }
    Invoke-AwsCli @(
        'pricing-plan-manager', 'cancel-subscription',
        '--arn', $SubscriptionArn, '--if-match', $subscription.eTag,
        '--profile', $Profile, '--region', $PlanRegion
    ) | Out-Null
}

if (-not $Execute) {
    Write-Output 'Dry run only. This script creates AWS resources only when run with -Execute and the confirmation phrase DEPLOY.'
    Write-Output 'When using the AWS root identity, deployment also requires the explicit -AllowRoot switch.'
    Write-Output 'Plan: ap-south-2 HTTP API, Cognito, provisioned DynamoDB, private S3, and CloudFront Free plan with a WAF rate limit.'
    Write-Output 'The HTTP API has a 1M requests/month free allowance for the first 12 months; excess Hyderabad requests are currently $1.05 per million, before data transfer.'
    Write-Output 'Email verification, SMS, custom domains, NAT, paid AI, and long-retention logs are excluded.'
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

if ((Test-StackExists $MainStack $Region) -or (Test-StackExists $WafStack $PlanRegion)) {
    throw 'A stack with the staging name already exists. Inspect it before deploying; this script will not update an existing environment.'
}

$plans = Invoke-AwsJson @(
    'pricing-plan-manager', 'list-subscriptions',
    '--profile', $Profile, '--region', $PlanRegion, '--output', 'json'
)
$freeCloudFrontPlans = @($plans.subscriptionSummaries | Where-Object {
    $_.planFamily -eq 'CloudFront' -and $_.planTier -eq 'FREE'
})
if ($freeCloudFrontPlans.Count -ge 3) {
    throw 'The AWS account already has the maximum of three CloudFront Free plan subscriptions.'
}

$confirmation = Read-Host 'This deploys the reviewed temporary staging stack. Type DEPLOY to proceed'
if ($confirmation -cne 'DEPLOY') {
    throw 'Deployment cancelled; no AWS resources were created.'
}

$packageRoot = Join-Path $env:TEMP ('blanket-run-api-' + [guid]::NewGuid().ToString('N'))
$packageZip = Join-Path $env:TEMP ('blanket-run-api-' + [guid]::NewGuid().ToString('N') + '.zip')
$subscriptionArn = $null
$mainStackCreated = $false
$wafStackCreated = $false
$environmentKeys = @('VITE_API_URL', 'VITE_COGNITO_REGION', 'VITE_COGNITO_USER_POOL_ID', 'VITE_COGNITO_CLIENT_ID')
$previousEnvironment = @{}
foreach ($key in $environmentKeys) {
    $previousEnvironment[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
}

try {
    New-Item -ItemType Directory -Path $packageRoot | Out-Null
    $requirements = Join-Path $RepositoryRoot 'backend\requirements-aws.txt'
    & python -m pip install --platform manylinux2014_x86_64 --only-binary=:all: --implementation cp --python-version 3.12 --target $packageRoot -r $requirements
    if ($LASTEXITCODE -ne 0) { throw 'Could not build the Python 3.12 Lambda package.' }
    foreach ($file in @('app.py', 'aws_runtime.py', 'presignup.py')) {
        Copy-Item (Join-Path $RepositoryRoot "backend\$file") $packageRoot
    }
    Compress-Archive -Path (Join-Path $packageRoot '*') -DestinationPath $packageZip

    $wafStackCreated = $true
    Invoke-AwsCli @(
        'cloudformation', 'deploy', '--template-file', (Join-Path $PSScriptRoot 'waf.yaml'),
        '--stack-name', $WafStack, '--profile', $Profile, '--region', $PlanRegion
    ) | Out-Null
    $webAclArn = Get-StackOutput $WafStack $PlanRegion 'WebAclArn'

    $mainStackCreated = $true
    Invoke-AwsCli @(
        'cloudformation', 'deploy', '--template-file', (Join-Path $PSScriptRoot 'staging.yaml'),
        '--stack-name', $MainStack, '--parameter-overrides', "WebAclArn=$webAclArn", 'BackendCodeKey=NONE',
        '--capabilities', 'CAPABILITY_IAM', '--profile', $Profile, '--region', $Region
    ) | Out-Null

    $distributionId = Get-StackOutput $MainStack $Region 'CloudFrontDistributionId'
    $distributionArn = Invoke-AwsCli @(
        'cloudfront', 'get-distribution', '--id', $distributionId,
        '--profile', $Profile, '--query', 'Distribution.ARN', '--output', 'text'
    )
    $subscriptionResult = Invoke-AwsJson @(
        'pricing-plan-manager', 'create-subscription',
        '--plan-family', 'CloudFront', '--plan-tier', 'FREE',
        '--resource-arns', $distributionArn, $webAclArn,
        '--approval-mode', 'IMMEDIATE', '--client-token', [guid]::NewGuid().ToString('N'),
        '--profile', $Profile, '--region', $PlanRegion, '--output', 'json'
    )
    $subscriptionArn = $subscriptionResult.subscription.arn
    $status = $subscriptionResult.subscription.status
    $deadline = (Get-Date).AddMinutes(10)
    while ($status -eq 'SYNC_IN_PROGRESS' -and (Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 15
        $subscriptionResult = Invoke-AwsJson @(
            'pricing-plan-manager', 'get-subscription', '--arn', $subscriptionArn,
            '--profile', $Profile, '--region', $PlanRegion, '--output', 'json'
        )
        $status = $subscriptionResult.subscription.status
    }
    if ($status -ne 'ACTIVE') {
        throw "CloudFront Free plan did not become active (status: $status)."
    }

    $bucket = Get-StackOutput $MainStack $Region 'FrontendBucketName'
    Invoke-AwsCli @(
        's3', 'cp', $packageZip, "s3://$bucket/deployment/backend.zip",
        '--profile', $Profile, '--region', $Region
    ) | Out-Null
    Invoke-AwsCli @(
        'cloudformation', 'deploy', '--template-file', (Join-Path $PSScriptRoot 'staging.yaml'),
        '--stack-name', $MainStack, '--parameter-overrides',
        "WebAclArn=$webAclArn", 'BackendCodeKey=deployment/backend.zip',
        '--capabilities', 'CAPABILITY_IAM', '--profile', $Profile, '--region', $Region
    ) | Out-Null

    $env:VITE_API_URL = '/api'
    $env:VITE_COGNITO_REGION = $Region
    $env:VITE_COGNITO_USER_POOL_ID = Get-StackOutput $MainStack $Region 'UserPoolId'
    $env:VITE_COGNITO_CLIENT_ID = Get-StackOutput $MainStack $Region 'UserPoolClientId'
    Push-Location (Join-Path $RepositoryRoot 'frontend')
    try {
        & npm run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend production build failed.' }
    }
    finally {
        Pop-Location
    }
    Invoke-AwsCli @(
        's3', 'sync', (Join-Path $RepositoryRoot 'frontend\dist'), "s3://$bucket/frontend/",
        '--delete', '--profile', $Profile, '--region', $Region
    ) | Out-Null
    Invoke-AwsCli @(
        'cloudfront', 'create-invalidation', '--distribution-id', $distributionId,
        '--paths', '/*', '--profile', $Profile
    ) | Out-Null

    Write-Output "Staging site: https://$(Get-StackOutput $MainStack $Region 'CloudFrontDomainName')"
    Write-Output "Create the first coordinator with backend\bootstrap_admin.py; no password is stored in this repository."
}
catch {
    $deploymentError = $_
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
        if ($subscriptionArn) { Cancel-FreeSubscription $subscriptionArn }
        if ($mainStackCreated) {
            Empty-StackBuckets $MainStack $Region
            Remove-StackIfPresent $MainStack $Region
        }
        if ($wafStackCreated) { Remove-StackIfPresent $WafStack $PlanRegion }
    }
    catch {
        throw "Deployment failed: $deploymentError Automatic cleanup also failed: $_"
    }
    throw $deploymentError
}
finally {
    foreach ($key in $environmentKeys) {
        [Environment]::SetEnvironmentVariable($key, $previousEnvironment[$key], 'Process')
    }
    if (Test-Path -LiteralPath $packageZip) {
        Remove-Item -LiteralPath $packageZip -Force
    }
    if (Test-Path -LiteralPath $packageRoot) {
        Remove-Item -LiteralPath $packageRoot -Recurse -Force
    }
}
