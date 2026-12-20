param(
    [switch]$Execute
)

$ErrorActionPreference = 'Stop'
$Profile = 'blanket-run-staging'
$Region = 'ap-south-2'
$MainStack = 'blanket-run-staging'
$GitHubRepository = 'suchir7/Blanket-Run-'
$GitHubPagesEndpoint = 'repos/suchir7/Blanket-Run-/pages'
$GitHubVariableNames = @('VITE_API_URL', 'VITE_COGNITO_REGION', 'VITE_COGNITO_USER_POOL_ID', 'VITE_COGNITO_CLIENT_ID')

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

function Get-GitHubPagesSite {
    try {
        Invoke-GhJson @('api', $GitHubPagesEndpoint) | Out-Null
        return $true
    }
    catch {
        if ($_.Exception.Message -match 'Not Found \(HTTP 404\)') {
            return $false
        }
        throw
    }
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
    Write-Output 'Dry run only. This removes the GitHub Pages site, its public build variables, and the Hyderabad staging stack only with -Execute and typed confirmation.'
    return
}

$hasMainStack = Test-StackExists $MainStack $Region
$repositoryVariables = Invoke-GhJson @('variable', 'list', '--repo', $GitHubRepository, '--json', 'name')
$stagingVariables = @($repositoryVariables | Where-Object { $_.name -in $GitHubVariableNames })
$hasPagesSite = Get-GitHubPagesSite

if (-not $hasMainStack -and -not $hasPagesSite -and $stagingVariables.Count -eq 0) {
    Write-Output 'No Blanket Run staging stack, Pages site, or build variables were found.'
    return
}

$confirmation = Read-Host 'This permanently deletes the staging app and its synthetic data. Type DELETE BLANKET RUN STAGING'
if ($confirmation.Trim() -cne 'DELETE BLANKET RUN STAGING') {
    throw 'Cleanup cancelled; no AWS or GitHub resources were changed.'
}

if ($hasPagesSite) {
    Invoke-GhCli @('api', '--method', 'DELETE', $GitHubPagesEndpoint) | Out-Null
}
foreach ($variable in $stagingVariables) {
    Invoke-GhCli @('variable', 'delete', $variable.name, '--repo', $GitHubRepository) | Out-Null
}

if ($hasMainStack) {
    $bucket = Get-StackOutput $MainStack $Region 'DeploymentBucketName'
    Invoke-AwsCli @('s3', 'rm', "s3://$bucket", '--recursive', '--profile', $Profile, '--region', $Region) | Out-Null
    Invoke-AwsCli @('cloudformation', 'delete-stack', '--stack-name', $MainStack, '--profile', $Profile, '--region', $Region) | Out-Null
    Invoke-AwsCli @('cloudformation', 'wait', 'stack-delete-complete', '--stack-name', $MainStack, '--profile', $Profile, '--region', $Region) | Out-Null
}

Write-Output 'GitHub Pages staging configuration and Hyderabad AWS staging resources were removed.'
