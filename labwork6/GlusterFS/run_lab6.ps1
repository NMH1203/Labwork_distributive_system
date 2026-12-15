param(
    [string]$Context = "remote-host",
    [int[]]$ServerCounts = @(2, 4, 6),
    [int]$SmallFiles = 1000,
    [int]$SmallSize = 4096,
    [int]$SmallWorkers = 8,
    [int]$LargeFiles = 6,
    [int]$LargeSizeMB = 128,
    [int]$Runs = 3
)

$ErrorActionPreference = "Continue"
$DockerDir = Join-Path $PSScriptRoot "docker"
$ComposeFile = Join-Path $DockerDir "docker-compose.yml"
$ResultsDir = Join-Path $PSScriptRoot "results"
if (Test-Path $ResultsDir) {
    Remove-Item -Recurse -Force $ResultsDir
}
New-Item -ItemType Directory -Force -Path $ResultsDir | Out-Null

function Invoke-Docker {
    param([string[]]$DockerArgs)
    & docker --context $Context @DockerArgs
    if ($LASTEXITCODE -ne 0) {
        throw "docker --context $Context $($DockerArgs -join ' ') failed with exit code $LASTEXITCODE"
    }
}

function Invoke-ContainerTask {
    param(
        [string]$Container,
        [string]$TaskName,
        [string]$Command,
        [string]$LogFile
    )
    $rcFile = "/tmp/${TaskName}.rc"
    $wrapped = "rm -f $rcFile; ($Command) > $LogFile 2>&1; echo `$? > $rcFile"
    Invoke-Docker @("exec", "-d", $Container, "bash", "-c", $wrapped)
    while ($true) {
        Start-Sleep -Seconds 2
        & docker --context $Context exec $Container test -f $rcFile 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            $rc = (& docker --context $Context exec $Container cat $rcFile).Trim()
            if ($rc -ne "0") {
                $tail = & docker --context $Context exec $Container tail -n 30 $LogFile 2>&1
                throw "Task '$TaskName' in '$Container' failed (rc=$rc):`n$($tail -join "`n")"
            }
            break
        }
    }
}

Write-Host "=== Checking Docker context '$Context' ==="
Invoke-Docker @("info", "--format", "{{.Name}} ({{.OperatingSystem}} / {{.Architecture}} / CPUs={{.NCPU}})")

Write-Host "=== Building labwork6-glusterfs image ==="
Invoke-Docker @("compose", "-f", $ComposeFile, "build")

foreach ($n in $ServerCounts) {
    Write-Host "`n============================================================"
    Write-Host "Running GlusterFS cluster with $n servers (replica 2)"
    Write-Host "============================================================"

    & docker --context $Context compose -f $ComposeFile down -v 2>&1 | Out-Null

    $services = @()
    for ($i = 1; $i -le $n; $i++) { $services += "gluster$i" }
    $services += "gluster-client"

    Invoke-Docker (@("compose", "-f", $ComposeFile, "up", "-d") + $services)

    Invoke-ContainerTask -Container "gluster1" -TaskName "setup_${n}" `
        -Command "/opt/scripts/setup_pool_and_vol.sh $n gv0" `
        -LogFile "/opt/results/setup_${n}.log"
    Invoke-Docker @("cp", "gluster1:/opt/results/setup_${n}.log", (Join-Path $ResultsDir "setup_${n}.log"))

    Invoke-ContainerTask -Container "gluster-client" -TaskName "mount_${n}" `
        -Command "/opt/scripts/mount_client.sh /mnt/glusterfs gluster1 gv0" `
        -LogFile "/opt/results/mount_${n}.log"

    if ($n -eq 4) {
        Write-Host "=== Running functional + HA failover test on 4-server cluster ==="
        Invoke-ContainerTask -Container "gluster-client" -TaskName "func_4" `
            -Command "/opt/scripts/test_functional.sh /mnt/glusterfs" `
            -LogFile "/opt/results/functional_4.log"

        $haLines = New-Object System.Collections.Generic.List[string]
        $haLines.Add("=== Brick layout across gluster1..4 ===")
        for ($i = 1; $i -le 4; $i++) {
            $haLines.Add("--- gluster${i}:/bricks/gv0/func_test ---")
            $out = & docker --context $Context exec "gluster$i" ls -la /bricks/gv0/func_test 2>&1
            foreach ($line in $out) { $haLines.Add([string]$line) }
        }

        $haLines.Add("=== Stopping gluster2 (failover test) ===")
        Invoke-Docker @("stop", "gluster2")
        Start-Sleep -Seconds 3
        $out = & docker --context $Context exec gluster-client bash -c "sha256sum -c /opt/results/func_checksums_before.txt && echo 'written during outage' > /mnt/glusterfs/func_test/failover.txt && cat /mnt/glusterfs/func_test/failover.txt" 2>&1
        foreach ($line in $out) { $haLines.Add([string]$line) }

        $haLines.Add("=== Restarting gluster2 (self-heal test) ===")
        Invoke-Docker @("start", "gluster2")
        Start-Sleep -Seconds 6
        $out = & docker --context $Context exec gluster1 gluster volume heal gv0 full 2>&1
        foreach ($line in $out) { $haLines.Add([string]$line) }
        Start-Sleep -Seconds 4
        $out = & docker --context $Context exec gluster1 gluster volume heal gv0 info 2>&1
        foreach ($line in $out) { $haLines.Add([string]$line) }
        $haLines.Add("--- gluster2:/bricks/gv0/func_test after heal ---")
        $out = & docker --context $Context exec gluster2 ls -la /bricks/gv0/func_test 2>&1
        foreach ($line in $out) { $haLines.Add([string]$line) }

        [System.IO.File]::WriteAllLines((Join-Path $ResultsDir "ha_4.log"), $haLines)
    }

    Write-Host "=== Running small-file benchmark ($n servers) ==="
    Invoke-ContainerTask -Container "gluster-client" -TaskName "sf_${n}" `
        -Command "python3 /opt/scripts/bench_smallfiles.py --mount /mnt/glusterfs --servers $n --files $SmallFiles --size $SmallSize --workers $SmallWorkers --runs $Runs --remount-cmd '/opt/scripts/mount_client.sh /mnt/glusterfs gluster1 gv0 >/dev/null' --out /opt/results/smallfiles_${n}.csv" `
        -LogFile "/opt/results/smallfiles_${n}.log"

    Write-Host "=== Running large-file benchmark ($n servers) ==="
    Invoke-ContainerTask -Container "gluster-client" -TaskName "lf_${n}" `
        -Command "/opt/scripts/bench_largefiles.sh $n $LargeFiles $LargeSizeMB $Runs" `
        -LogFile "/opt/results/largefiles_${n}.log"

    Invoke-Docker @("cp", "gluster-client:/opt/results/.", $ResultsDir)
}

Write-Host "=== Tearing down cluster ==="
& docker --context $Context compose -f $ComposeFile down -v 2>&1 | Out-Null

Write-Host "Done! Results saved under $ResultsDir"
