# Test the setup in Windows: silent install, update, install while in use, uninstall. Leaves the PC as it was.
#   install-test.ps1 -Setup <setup.exe> -Version 0.4.0-beta.1 [-Llama <llama-server.exe> -Gguf <tiny.gguf>]
# Start it with powershell -ExecutionPolicy Bypass -File, not inside an open PowerShell: it changes its environment.
# Works on its own settings folder, so the user's own oc and opencode settings are not touched.
param([Parameter(Mandatory)][string]$Setup, [Parameter(Mandatory)][string]$Version, [string]$Llama, [string]$Gguf)
$ErrorActionPreference='Continue'; [Console]::OutputEncoding=[Text.Encoding]::UTF8
$dir="$env:LOCALAPPDATA\Programs\oc-local-opencode"; $lnk="$env:APPDATA\Microsoft\Windows\Start Menu\Programs\oc (local opencode).lnk"
$key='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\oc-local-opencode'; $script:bad=0
$saved="$env:LOCALAPPDATA\oc-install-test-path.xml"      # the real PATH, in case this test is cut off
if(Test-Path $dir){ "STOP: oc is installed here already"; exit 9 }
function Check($what,$ok,$more){ if($ok){"PASS $what"}else{"FAIL $what  $more"; $script:bad++} }
function Run($exe,$a){ $p=Start-Process $exe -ArgumentList $a -PassThru; $null=$p.Handle; if(-not $p.WaitForExit(90000)){$p.Kill(); return 'hung'}; $p.ExitCode }
function UserPath { $k=[Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment'); $v=$k.GetValue('Path',$null,'DoNotExpandEnvironmentNames'); $t= if($null -ne $v){$k.GetValueKind('Path')}; $k.Close(); ,@($v,$t) }
function SetUserPath($v,$t){ $k=[Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment',$true); if($null -eq $v){$k.DeleteValue('Path',$false)}else{$k.SetValue('Path',$v,$t)}; $k.Close()
  [void][OcTest.U]::SendMessageTimeout([IntPtr]0xffff,0x1A,[IntPtr]::Zero,'Environment',2,5000,[ref][IntPtr]::Zero) }
Add-Type -Namespace OcTest -Name U -MemberDefinition '[DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageTimeout(IntPtr h,uint m,IntPtr w,string l,uint f,uint t,ref IntPtr r);'
function Gone { for($i=0;$i -lt 240 -and (Get-Process Un,Un_*,Au_* -ErrorAction SilentlyContinue);$i++){Start-Sleep -Milliseconds 250}; -not (Test-Path $dir) }
$t="$env:TEMP\oc-install-test"; Remove-Item -Recurse -Force $t -ErrorAction SilentlyContinue; New-Item -ItemType Directory "$t\home" | Out-Null
$env:OC_HOME="$t\home"; $env:OPENCODE_CONFIG_DIR="$t\home\opencode"; $env:OC_GATE_PORT='16262'; $env:OC_SWAP_PORT='16263'; $env:OC_MODEL_PORT='17001'
if(Test-Path $saved){ $s=Import-Clixml $saved; SetUserPath $s.v $s.t; "restored the PATH of a test that was cut off" }
$was=UserPath; @{v=$was[0];t=[string]$was[1]} | Export-Clixml $saved
try {
  $long=((1..400 | % { "%SystemDrive%\folder$_" }) -join ';'); SetUserPath $long 'ExpandString'
  Check 'install: exit 0' (($r=Run $Setup '/S') -eq 0) $r
  $p=UserPath
  Check "PATH of $($long.Length) characters: oc added at the end, nothing cut, same type" ($p[0] -eq "$long;$dir\bin" -and $p[1] -eq 'ExpandString') "$($p[0].Length) $($p[1])"
  $e=Get-ItemProperty $key -ErrorAction SilentlyContinue
  Check 'Apps entry' ($e.DisplayVersion -eq $Version -and $e.EstimatedSize -gt 10000) $e.DisplayVersion
  Check 'Start menu' (Test-Path $lnk)
  Check 'licences' ((Get-ChildItem "$dir\licenses").Count -eq 3)
  $env:PATH=[Environment]::ExpandEnvironmentVariables("$env:SystemRoot\System32;$dir\bin")
  $o=(cmd /c "oc help 2>&1") -join "`n"; Check 'a new terminal finds oc, and it knows its version' ($o -match [regex]::Escape($Version)) $o
  $o=(oc status 2>&1) -join "`n"; Check 'oc status' ($LASTEXITCODE -eq 0 -and $o -match 'oc model add') $o
  if($Llama){
    $o=(oc model add --server $Llama --gguf $Gguf --name tiny --context 16384 2>&1) -join "`n"; Check 'model add' ($LASTEXITCODE -eq 0) $o
    $o=(oc ask --max-tokens 20 "/no_think Say OK" 2>&1) -join "`n"; Check 'oc ask' ($LASTEXITCODE -eq 0) $o
    Check 'update while a model is loaded but idle: exit 0' (($r=Run $Setup '/S') -eq 0) $r
    $o=(oc status 2>&1) -join "`n"; Check 'services were stopped, the model is still known' ($o -match 'llama-swap stopped' -and $o -match 'default model: tiny') $o
    Check 'no program of oc is left running' (-not (Get-Process | ? { $_.Path -like "$dir\*" -or $_.Path -eq $Llama }))
    $o=(oc ask --max-tokens 20 "/no_think Say OK" 2>&1) -join "`n"; Check 'oc ask after the update' ($LASTEXITCODE -eq 0) $o
    $env:OC_OPENCODE="$env:SystemRoot\System32\PING.EXE"; $s=Start-Process "$dir\bin\oc.exe" -ArgumentList '-n','60','127.0.0.1' -PassThru -WindowStyle Hidden; Start-Sleep 3
    Check 'setup while an opencode window is open: exit 2' (($r=Run $Setup '/S') -eq 2) $r
    Check 'uninstall while a window is open: exit 2' (($r=Run "$dir\uninstall.exe" "/S _?=$dir") -eq 2) $r
    $o=(oc status 2>&1) -join "`n"; Check 'both left the running oc alone' ($o -match 'llama-swap running' -and $o -match 'windows: 1') $o
    taskkill /f /t /pid $s.Id 2>&1 | Out-Null; $env:OC_OPENCODE=$null; Start-Sleep 1
  } else { Check 'install over itself: exit 0' (($r=Run $Setup '/S') -eq 0) $r }
  $p=UserPath; Check 'PATH has oc once' (($p[0] -split ';' | ? { $_ -eq "$dir\bin" }).Count -eq 1)
  Run "$dir\uninstall.exe" '/S' | Out-Null
  Check 'uninstall: folder gone' (Gone) ((Get-ChildItem $dir -Recurse -Name -ErrorAction SilentlyContinue) -join ' ')
  Check 'uninstall: PATH as before' ((UserPath)[0] -eq $long) (UserPath)[0].Length
  Check 'uninstall: Apps entry and Start menu gone' (-not (Test-Path $key) -and -not (Test-Path $lnk))
  if($Llama){
    Check 'uninstall keeps the settings' (Test-Path "$t\home\.config\oc\models\tiny.yaml")
    Run $Setup '/S' | Out-Null; $o=(& "$dir\bin\oc.exe" model 2>&1) -join "`n"; Check 'installed again: the model is still there' ($o -match '\* tiny') $o
    Run "$dir\uninstall.exe" '/S /FORGET' | Out-Null; $g=Gone
    $j=Get-Content "$t\home\opencode\opencode.json" -Raw
    Check 'uninstall /FORGET: settings, logs and the opencode entry gone' ($g -and -not (Test-Path "$t\home\.config\oc") -and -not (Test-Path "$t\home\.local\state\oc") -and $null -ne $j -and $j -notmatch 'tiny|16262|"local"') $j
    Check 'the model file is still there' (Test-Path $Gguf)
  }
} finally {
  SetUserPath $was[0] $(if($null -ne $was[1]){$was[1]}else{'ExpandString'})
  if(Test-Path "$dir\uninstall.exe"){ Run "$dir\uninstall.exe" '/S' | Out-Null; [void](Gone); SetUserPath $was[0] $(if($null -ne $was[1]){$was[1]}else{'ExpandString'}) }
  Remove-Item -Recurse -Force $t -ErrorAction SilentlyContinue
}
$now=UserPath; Check 'the PATH from before the test is back' ($now[0] -ceq $was[0]); if($now[0] -ceq $was[0]){ Remove-Item $saved }
if($script:bad){"INSTALL TEST: $($script:bad) FAILED"; exit 1}else{'INSTALL TEST PASSED'}
