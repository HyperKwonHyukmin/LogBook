# Hi-TESS 서버 콘솔을 사용자 '시작 프로그램' 폴더에 등록한다(계획 81, 2026-12-07 부터).
# 로그온 때 콘솔이 뜨고, 콘솔이 WorkBench 와 LogBook 관리 프로그램을 숨김 모드로 띄운다.
# 비밀번호, 관리자 권한, 보안 정책 설정 불필요.
#
# 설치: 그대로 실행
#   .\install-autostart.ps1
#   - 'Hi-TESS 서버 콘솔' 바로가기를 만들고, 옛 관리 창 바로가기(Logbook_Server.bat, HiTESS_Server.bat 을 띄우는 것)는 지운다.
#     옛 바로가기가 남으면 로그온 때 관리 프로그램이 둘 뜨려다 하나가 '이미 실행 중' 경고를 띄운다.
#
# 제거: -Uninstall
#   .\install-autostart.ps1 -Uninstall
[CmdletBinding()]
param(
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'

$Root = $PSScriptRoot
$ConsoleBat = Join-Path $Root 'HiTESS_Console.bat'
$StartupDir = [Environment]::GetFolderPath('Startup')
$ShortcutPath = Join-Path $StartupDir 'Hi-TESS 서버 콘솔.lnk'
$shell = New-Object -ComObject WScript.Shell

if ($Uninstall) {
    if (Test-Path $ShortcutPath) {
        Remove-Item -Force $ShortcutPath
        Write-Host "자동 시작 등록을 제거했습니다: $ShortcutPath"
    } else {
        Write-Host "자동 시작 등록이 없습니다(건너뜀): $ShortcutPath"
    }
    exit 0
}

if (-not (Test-Path $ConsoleBat)) {
    throw "HiTESS_Console.bat 가 없습니다: $ConsoleBat"
}

# 옛 관리 창 바로가기 지우기(대상 파일 이름으로 찾는다)
$oldTargets = @('Logbook_Server.bat', 'HiTESS_Server.bat')
Get-ChildItem -Path $StartupDir -Filter '*.lnk' -ErrorAction SilentlyContinue | ForEach-Object {
    $target = $shell.CreateShortcut($_.FullName).TargetPath
    if ($target -and ($oldTargets -contains (Split-Path $target -Leaf))) {
        Remove-Item -Force $_.FullName
        Write-Host "옛 바로가기를 지웠습니다: $($_.Name)  (대상 $target)"
    }
}

$shortcut = $shell.CreateShortcut($ShortcutPath)
$shortcut.TargetPath = $ConsoleBat
$shortcut.WorkingDirectory = $Root
$shortcut.Description = 'Hi-TESS 서버 콘솔(WorkBench, LogBook)'
$shortcut.WindowStyle = 7      # 최소화: bat 창은 바로 닫히고 콘솔 창만 뜬다
$shortcut.Save()

Write-Host ""
Write-Host "자동 시작 등록 완료:"
Write-Host "  바로가기: $ShortcutPath"
Write-Host "  대상:     $ConsoleBat"
Write-Host ""
Write-Host "다음 로그온 때 Hi-TESS 서버 콘솔이 뜨고 두 서버를 띄웁니다."
Write-Host "제거: .\install-autostart.ps1 -Uninstall"
