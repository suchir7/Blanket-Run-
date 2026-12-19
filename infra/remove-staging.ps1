param(
    [switch]$Execute
)

$ErrorActionPreference = 'Stop'
$Profile = 'blanket-run-staging'
$Region = 'ap-south-2'
$PlanRegion = 'us-east-1'
$MainStack = 'blanket-run-staging'
$WafStack = 'blanket-run-staging-waf'

function Invoke-AwsCli {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)
    $output = & aws @Arguments --no-cli-pager 2>&1
    $exitCode = $LASTEXITCODE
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

function Disable-Distribution {
    param([string]$DistributionId)
    $current = Invoke-AwsJson @(
        'cloudfront', 'get-distribution-config', '--id', $DistributionId,
        '--profile', $Profile, '--output', 'json'
    )
    if (-not $current.DistributionConfig.Enabled) { return }
    $current.DistributionConfig.Enabled = $false
    $configPath = Join-Path $env:TEMP ('blanket-run-cloudfront-' + [guid]::NewGuid().ToString('N') + '.json')
    try {
        $json = $current.DistributionConfig | ConvertTo-Json -Depth 100
        [IO.File]::WriteAllText($configPath, $json, (New-Object System.Text.UTF8Encoding($false)))
        Invoke-AwsCli @(
            'cloudfront', 'update-distribution', '--id', $DistributionId,
            '--if-match', $current.ETag, '--distribution-config', "file://$configPath",
            '--profile', $Profile
        ) | Out-Null
        Invoke-AwsCli @('cloudfront', 'wait', 'distribution-deployed', '--id', $DistributionId, '--profile', $Profile) | Out-Null
    }
    finally {
        if (Test-Path -LiteralPath $configPath) {
            Remove-Item -LiteralPath $configPath -Force
        }
    }
}

if (-not $Execute) {
    Write-Output 'Dry run only. This script disables the site, cancels its CloudFront Free plan, empties the stack-owned static bucket, and deletes both stacks only with -Execute and typed confirmation.'
    return
}

$hasMainStack = Test-StackExists $MainStack $Region
$hasWafStack = Test-StackExists $WafStack $PlanRegion
if (-not $hasMainStack -and -not $hasWafStack) {
    Write-Output 'No Blanket Run staging stacks were found.'
    return
}

$confirmation = Read-Host 'This permanently deletes the staging app and its synthetic data. Type DELETE BLANKET RUN STAGING'
if ($confirmation -cne 'DELETE BLANKET RUN STAGING') {
    throw 'Cleanup cancelled; no AWS resources were changed.'
}

$distributionId = $null
$bucket = $null
$distributionArn = $null
$webAclArn = $null
if ($hasMainStack) {
    $distributionId = Get-StackOutput $MainStack $Region 'CloudFrontDistributionId'
    $bucket = Get-StackOutput $MainStack $Region 'FrontendBucketName'
    $distributionArn = Invoke-AwsCli @(
        'cloudfront', 'get-distribution', '--id', $distributionId,
        '--profile', $Profile, '--query', 'Distribution.ARN', '--output', 'text'
    )
}
if ($hasWafStack) {
    $webAclArn = Get-StackOutput $WafStack $PlanRegion 'WebAclArn'
}

if ($distributionId) {
    Disable-Distribution $distributionId
}

if ($distributionArn -or $webAclArn) {
    $plans = Invoke-AwsJson @(
        'pricing-plan-manager', 'list-subscriptions',
        '--profile', $Profile, '--region', $PlanRegion, '--output', 'json'
    )
    $relatedPlans = @($plans.subscriptionSummaries | Where-Object {
        ($distributionArn -and $_.resourceArns -contains $distributionArn) -or
        ($webAclArn -and $_.resourceArns -contains $webAclArn)
    })
    foreach ($summary in $relatedPlans) {
        $details = Invoke-AwsJson @(
            'pricing-plan-manager', 'get-subscription', '--arn', $summary.arn,
            '--profile', $Profile, '--region', $PlanRegion, '--output', 'json'
        )
        if ($details.subscription.planTier -ne 'FREE') {
            throw "Refusing to cancel the non-free CloudFront plan '$($details.subscription.planTier)'."
        }
        Invoke-AwsCli @(
            'pricing-plan-manager', 'cancel-subscription',
            '--arn', $details.subscription.arn, '--if-match', $details.subscription.eTag,
            '--profile', $Profile, '--region', $PlanRegion
        ) | Out-Null
    }
}

if ($bucket) {
    Invoke-AwsCli @('s3', 'rm', "s3://$bucket", '--recursive', '--profile', $Profile, '--region', $Region) | Out-Null
}
if ($hasMainStack) {
    Invoke-AwsCli @('cloudformation', 'delete-stack', '--stack-name', $MainStack, '--profile', $Profile, '--region', $Region) | Out-Null
    Invoke-AwsCli @('cloudformation', 'wait', 'stack-delete-complete', '--stack-name', $MainStack, '--profile', $Profile, '--region', $Region) | Out-Null
}
if ($hasWafStack) {
    Invoke-AwsCli @('cloudformation', 'delete-stack', '--stack-name', $WafStack, '--profile', $Profile, '--region', $PlanRegion) | Out-Null
    Invoke-AwsCli @('cloudformation', 'wait', 'stack-delete-complete', '--stack-name', $WafStack, '--profile', $Profile, '--region', $PlanRegion) | Out-Null
}

Write-Output 'Blanket Run staging resources were removed.'
