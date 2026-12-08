# Kept as the reference for the pod inspector's AWS cost audit (pod-inspector/audit.py, view "AWS cost audit").
# Extend both together: a new check here is one Check in audit.CHECKS plus its IAM action in terraform/iam.tf.
# aws-cost-audit.ps1 - final: JSON output + compact parsing, no wide tables, no pager
$ErrorActionPreference = "Continue"
$env:AWS_PAGER = ""   # never wait for 'q'

Write-Host ""
Write-Host "=== [0] Current AWS identity ===" -ForegroundColor Magenta
aws sts get-caller-identity --output table --no-cli-pager

$start = (Get-Date).AddDays(-8).ToString("yyyy-MM-dd")
$end   = (Get-Date).AddDays(1).ToString("yyyy-MM-dd")
$y     = (Get-Date).AddDays(-1).ToString("yyyy-MM-dd")
$today = (Get-Date).ToString("yyyy-MM-dd")

# $usageOnly: leave out Credit and Refund records, so the numbers are usage before credits (on a Free plan
# account, credits cancel each service's usage and the unfiltered cost is about $0).
function Show-CostBy($groupKey, $from, $to, $title, $usageOnly) {
  Write-Host ""
  Write-Host "=== $title ($from -> $to) ===" -ForegroundColor Cyan
  $tmp = Join-Path $env:TEMP "ce-$groupKey.json"
  if ($usageOnly) {
    $filterFile = "$env:TEMP\ce-filter.json"
    '{"Not":{"Dimensions":{"Key":"RECORD_TYPE","Values":["Credit","Refund"]}}}' | Out-File -FilePath $filterFile -Encoding ascii
    aws ce get-cost-and-usage --region us-east-1 --no-cli-pager --output json `
      --time-period "Start=$from,End=$to" --granularity DAILY --metrics UnblendedCost `
      --group-by "Type=DIMENSION,Key=$groupKey" --filter "file://$filterFile" | Out-File -FilePath $tmp -Encoding utf8
  } else {
    aws ce get-cost-and-usage --region us-east-1 --no-cli-pager --output json `
      --time-period "Start=$from,End=$to" --granularity DAILY --metrics UnblendedCost `
      --group-by "Type=DIMENSION,Key=$groupKey" | Out-File -FilePath $tmp -Encoding utf8
  }
  $j = Get-Content $tmp -Raw | ConvertFrom-Json
  "{0,-12} {1,-48} {2,10}" -f "DATE", $groupKey, "COST(USD)"
  "{0,-12} {1,-48} {2,10}" -f "----", ("-" * 48), "---------"
  foreach ($day in $j.ResultsByTime) {
    $d = $day.TimePeriod.Start
    foreach ($g in $day.Groups) {
      $amt = [double]$g.Metrics.UnblendedCost.Amount
      if ($amt -ne 0) {
        "{0,-12} {1,-48} {2,10:F2}" -f $d, $g.Keys[0], $amt
      }
    }
  }
}

Show-CostBy "SERVICE"    $start $end  "[1] Daily usage by service (before credits)" $true
Show-CostBy "USAGE_TYPE" $y     $end  "[2] Yesterday and today so far by usage type (before credits)" $true
Show-CostBy "RECORD_TYPE" $start $end "[3] Usage, credits and refunds" $false

Write-Host ""
Write-Host "Done." -ForegroundColor Green

foreach ($r in @("eu-west-1","ap-east-1")) {
  Write-Host ""
  Write-Host "================ INVENTORY: $r ================" -ForegroundColor Yellow

  Write-Host "--- Running EC2 count (the big cost lever) ---"
  $ids = aws ec2 describe-instances --region $r --filters Name=instance-state-name,Values=running --query "Reservations[].Instances[].InstanceId" --output text
  if ($ids) { "running count: " + @($ids).Count } else { "running count: 0" }

  Write-Host "--- Load balancers v2 (NLB/ALB bill hourly) ---"
  aws elbv2 describe-load-balancers --region $r --output table

  Write-Host "--- Classic ELBs ---"
  aws elb describe-load-balancers --region $r --output table 2>$null

  Write-Host "--- Available (orphan) EBS volumes ---"
  aws ec2 describe-volumes --region $r --filters Name=status,Values=available --output table

  Write-Host "--- Elastic IPs (AssociationId empty = idle, billed) ---"
  aws ec2 describe-addresses --region $r --output table

  Write-Host "--- NAT Gateways ---"
  aws ec2 describe-nat-gateways --region $r --filter Name=state,Values=available,pending --output table

  Write-Host "--- EKS clusters ---"
  aws eks list-clusters --region $r --output table 2>$null
}

Write-Host ""
Write-Host "Done." -ForegroundColor Green