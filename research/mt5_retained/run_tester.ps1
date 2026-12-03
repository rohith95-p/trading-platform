param(
    [Parameter(Mandatory=$true)][string]$Terminal,
    [Parameter(Mandatory=$true)][ValidateSet('portfolio','filtered','breakout','london')][string]$Roster,
    [Parameter(Mandatory=$true)][int]$Year,
    [string]$FromDate,
    [string]$ToDate,
    [ValidateSet('evaluation','funded')][string]$Phase='evaluation',
    [ValidateRange(1,7)][int]$Mask=7,
    [switch]$PayoutGuard,
    [ValidateSet('uniform','phase_split')][string]$Policy='uniform',
    [ValidatePattern('^[a-zA-Z0-9]+$')][string]$Attempt,
    [string]$OutputDirectory,
    [long]$ExpectedTicks=0,
    [ValidateSet('RetainedAtlas','RetainedAiResearch','RetainedStructureResearch','GoldNYInitialBalance','EMAStackResearch','GoldTapeResearch','CompressionVwapResearch')][string]$Expert='RetainedAtlas',
    [ValidatePattern('^[a-zA-Z0-9_]+\.csv$')][string]$AIModelFile,
    [ValidatePattern('^[a-zA-Z0-9_]+\.csv$')][string]$StructureFile,
    [switch]$IncludeNewSetups,
    [switch]$StructureStandalone,
    [switch]$ResearchFundedSizing,
    [ValidateSet('0','35','65')][string]$FixedTwoBudget='0',
    [ValidateSet('1.5','2.0')][string]$StandaloneStopATR='2.0',
    [ValidateSet('0.02','0.03')][string]$StandaloneMaxLots='0.02',
    [ValidateSet('1.0','1.5','2.0')][string]$StopATR='1.0',
    [ValidateRange(1,4)][int]$Setup=1,
    [ValidatePattern('^[a-zA-Z0-9_]+\.csv$')][string]$SignalFile,
    [switch]$EnforceAtlas,
    [switch]$StructureExits,
    [ValidateSet('1.5','2.0')][string]$StructureStopATR='2.0',
    [switch]$Visual,
    [switch]$Compile
)
$ErrorActionPreference='Stop'
if($Year -notin (2022..2026) -and !($Year -eq 2020 -and $StructureExits)){
    throw 'This research batch covers 2022 through 2026, plus the 2020 structure replay.'
}
if($Expert -eq 'CompressionVwapResearch' -and (!$SignalFile -or $Phase -ne 'evaluation')){
    throw 'Vector research requires a local signals file and the evaluation phase.'
}
if($StructureExits -and $Expert -ne 'CompressionVwapResearch'){throw 'Structure exits require the vector research expert.'}
if($AIModelFile -and $Expert -ne 'RetainedAiResearch'){throw 'AI model files require the AI research expert.'}
if($Expert -eq 'RetainedStructureResearch' -and (!$StructureFile -or $Roster -ne 'portfolio' -or $Mask -ne 5)){
    throw 'Structure research requires a vector file and the filtered Asian and London portfolio.'
}
if($StructureStandalone -and ($Expert -ne 'RetainedStructureResearch' -or !$IncludeNewSetups)){
    throw 'Standalone signal research requires the structure expert and its new-signal path.'
}
if($Expert -eq 'RetainedAiResearch' -and ($Roster -ne 'portfolio' -or $Mask -ne 5)){
    throw 'The AI research expert is configured for the filtered Asian and London portfolio.'
}
$terminalRoot=(Resolve-Path -LiteralPath $Terminal).Path
$root=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$resultDir=Join-Path $root 'research/results/retained_mt5'
if($PayoutGuard -or $Attempt){$resultDir=Join-Path $root 'research/results/guarded_retained_mt5'}
if($OutputDirectory){$resultDir=[IO.Path]::GetFullPath($OutputDirectory)}
$exe=Join-Path $terminalRoot 'terminal64.exe'
if(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object Path -eq $exe){throw 'Selected isolated tester is already running.'}
$recordId="RetainedRun_"+[guid]::NewGuid().ToString("N")
$sourceDir=Join-Path $terminalRoot 'MQL5/Experts/RetainedResearch'
New-Item -ItemType Directory -Force $sourceDir,$resultDir | Out-Null
if($Compile){
 Get-ChildItem -LiteralPath $PSScriptRoot -File | Where-Object Extension -in '.mqh','.mq5' | Copy-Item -Destination $sourceDir -Force
 $editor=Join-Path $terminalRoot 'MetaEditor64.exe'
 $src=Join-Path $sourceDir "$Expert.mq5"
 $log=Join-Path $terminalRoot ($recordId+'_compile.log')
 $p=Start-Process $editor -ArgumentList '/portable',('/compile:"'+$src+'"'),('/log:"'+$log+'"') -WindowStyle Hidden -PassThru
 $p.WaitForExit()
 $end=(Get-Content $log -Tail 1)
 if($end -notmatch '0 errors'){Get-Content $log -Tail 20;throw 'Compilation failed.'}
 $end
}
if(!(Test-Path "$sourceDir/$Expert.ex5")){throw 'EA binary missing.'}
$id=@{portfolio=0;filtered=1;breakout=2;london=3}[$Roster]
$suffix=if($Phase -eq 'evaluation'){''}else{"_$Phase"}
$name="${Year}_${Roster}${suffix}"
if($Expert -ne 'RetainedAtlas'){$name="${Expert}_${name}"}
if($Expert -eq 'RetainedAiResearch'){$name+=if($AIModelFile){'_selected'}else{'_control'}}
if($Expert -eq 'RetainedStructureResearch'){$name+=if($IncludeNewSetups){'_combined'}else{'_enhanced'}}
if($Expert -eq 'EMAStackResearch'){$name+='_atr'+$StopATR.Replace('.','p')}
if($Expert -eq 'GoldTapeResearch'){$name+='_setup'+$Setup}
if($Expert -eq 'CompressionVwapResearch'){
    $name+=if($EnforceAtlas){'_atlas'}else{'_control'}
}
if(($PayoutGuard -or $Attempt) -and $Mask -ne 7){$name+='_mask'+$Mask}
if($Policy -eq 'phase_split'){$name+='_phase_split'}
if($Attempt){$name+='_'+$Attempt}
$base=$recordId
$preset=$base+'.set'
$presetLines=@("RecordID=$recordId"; "Roster=$id"; "Mask=$Mask"; ("PayoutGuard="+$PayoutGuard.IsPresent.ToString().ToLowerInvariant()); ("FundedProtector="+($Phase -eq 'funded').ToString().ToLowerInvariant()))
if($Expert -eq 'RetainedAiResearch' -and $AIModelFile){$presetLines+="AIModelFile=$AIModelFile"}
if($Expert -eq 'RetainedStructureResearch'){
    $presetLines+=("ResearchFundedSizing="+$ResearchFundedSizing.IsPresent.ToString().ToLowerInvariant())
    $presetLines+="ResearchFixedTwoBudget=$FixedTwoBudget"
    $presetLines+=@("StructureFile=$StructureFile",("IncludeNewSetups="+$IncludeNewSetups.IsPresent.ToString().ToLowerInvariant()),("StructureStandalone="+$StructureStandalone.IsPresent.ToString().ToLowerInvariant()),"StandaloneStopATR=$StandaloneStopATR","StandaloneMaxLots=$StandaloneMaxLots")
}
if($Expert -eq 'EMAStackResearch'){$presetLines+="StopATR=$StopATR"}
if($Expert -eq 'GoldTapeResearch'){$presetLines+="Setup=$Setup"}
if($Expert -eq 'CompressionVwapResearch'){
    $presetLines+=@("SignalFile=$SignalFile",("EnforceAtlas="+$EnforceAtlas.IsPresent.ToString().ToLowerInvariant()),
                    ("StructureExits="+$StructureExits.IsPresent.ToString().ToLowerInvariant()),
                    "StructureStopATR=$StructureStopATR")
}
$presetLines | Set-Content (Join-Path $terminalRoot "MQL5/Profiles/Tester/$preset") -Encoding Unicode
if(!$FromDate){$FromDate="$Year.01.01"}
if(!$ToDate){$ToDate=if($Year -eq 2026){'2026.11.01'}else{([string]($Year+1))+'.01.01'}}
$lev=if($Phase -eq 'funded'){'1:50'}else{'1:100'}
$profile=Get-Content (Join-Path $terminalRoot 'arch48_default.ini') -Raw
$values=@{Expert="RetainedResearch\$Expert.ex5";ExpertParameters=$preset;Report=$base;FromDate=$FromDate;ToDate=$ToDate;Leverage=$lev}
foreach($k in $values.Keys){$profile=[regex]::Replace($profile,("(?m)^"+$k+"=[^\r\n]*"),($k+'='+$values[$k]))}
if($Visual){
    if($profile -notmatch '(?m)^Visual=\d+'){throw 'The tester profile is missing its visual-mode setting.'}
    $profile=[regex]::Replace($profile,'(?m)^Visual=\d+','Visual=1')
    if($profile -notmatch '(?m)^Optimization=0\s*$'){throw 'Visual verification requires a single test.'}
}
if($profile -notmatch 'Expert=RetainedResearch' -or $profile -notmatch 'Model=4' -or $profile -notmatch 'AllowLiveTrading=0'){throw 'Tester configuration mismatch.'}
$cfg=Join-Path $terminalRoot ($base+'.ini')
$profile | Set-Content $cfg
$time=(Get-Date)
$windowStyle=if($Visual){'Normal'}else{'Hidden'}
$proc=Start-Process $exe -ArgumentList '/portable',('/config:"'+$cfg+'"') -WindowStyle $windowStyle -PassThru
$proc.WaitForExit()
$html=Get-Item (Join-Path $terminalRoot ($base+'.htm'))
if($html.LastWriteTime -lt $time -or $html.Length -lt 10000){throw 'New complete report missing.'}
$report=Get-Content $html.FullName -Raw -Encoding Unicode
if(!$report.Contains("M15 ($FromDate - $ToDate)") -or
   (!$report.Contains('100% real ticks') -and !($ExpectedTicks -gt 0 -and $report.Contains('99% real ticks')))){
    throw "Tester did not complete the requested real-tick period for $name."
}
if($ExpectedTicks -gt 0){
    $count=[regex]::Match($report,'>Ticks:</td>\s*<td[^>]*><b>([\d ]+)</b></td>')
    if(!$count.Success -or [long]($count.Groups[1].Value -replace ' ','') -ne $ExpectedTicks){
        throw "Tester tick count does not match the verified archive for $name."
    }
}
$common=Join-Path $env:APPDATA 'MetaQuotes/Terminal/Common/Files'
$dealFile=Get-Item -LiteralPath (Join-Path $common ($recordId+'.csv')) -ErrorAction SilentlyContinue
if(!$dealFile -or $dealFile.Length -eq 0){throw "Missing deal export for $recordId. Compile the matching EA and retry."}
$report.Replace($base+'-', $name+'-').Replace($base+'.png',$name+'.png') | Set-Content (Join-Path $resultDir ($name+'.htm')) -Encoding Unicode
Get-ChildItem -Path (Join-Path $terminalRoot ($base+'*.png')) | ForEach-Object {Copy-Item $_.FullName (Join-Path $resultDir ($_.Name.Replace($base,$name))) -Force}
Copy-Item -LiteralPath $dealFile.FullName -Destination (Join-Path $resultDir ($name+'_deals.csv')) -Force
if($Expert -in 'EMAStackResearch','GoldTapeResearch','CompressionVwapResearch'){
    Copy-Item -LiteralPath (Join-Path $common ($recordId+'_screen.csv')) -Destination (Join-Path $resultDir ($name+'_screen.csv')) -Force
}
if($Expert -eq 'RetainedAiResearch'){
    Copy-Item -LiteralPath (Join-Path $common ($recordId+'_candidates.csv')) -Destination (Join-Path $resultDir ($name+'_candidates.csv')) -Force
}
if($Expert -eq 'RetainedStructureResearch'){
    Copy-Item -LiteralPath (Join-Path $common ($recordId+'_structure.csv')) -Destination (Join-Path $resultDir ($name+'_structure.csv')) -Force
}
Write-Output "Finished $name"
