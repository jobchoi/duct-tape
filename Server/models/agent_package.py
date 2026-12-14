"""Build a small public agent archive from a fixed, secret-free allowlist."""
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from Server.models.application_catalog import module_paths

FILES = (
    'InstallAgent.bat', 'Main.bat', 'Config/Applications.json', 'Scripts/ApplicationMedia.ps1', 'Scripts/InvokeApplications.ps1',
    'Scripts/Agent.ps1', 'Scripts/JobProgress.ps1', 'Scripts/ProgressDelivery.ps1', 'Scripts/AgentRegistration.ps1', 'Scripts/AgentActions.ps1', 'Scripts/ClientSetup.ps1',
    'Scripts/LicenseKeys.ps1', 'Scripts/Common.ps1', 'Scripts/OfficeConfiguration.ps1', 'Scripts/InstallAgent.ps1', 'Scripts/ReportStatus.ps1',
    'Scripts/RunAgentJob.ps1', 'Scripts/PrepareAgentMedia.ps1', 'Scripts/Test-DeploymentPrerequisites.ps1',
    'Modules/01_GetInfo.ps1', 'Modules/02_CheckOffice.ps1', 'Modules/03_RemoveOffice.ps1',
    'Modules/04_InstallOffice.ps1', 'Modules/05_CheckHancom.ps1', 'Modules/06_InstallHancom.ps1',
)


def usb_registration(source):
    script = source.decode('utf-8-sig').replace('\r\n', '\n')
    original = '$body=@{device_id=$DeviceId;hostname=$Hostname} | ConvertTo-Json -Compress'
    if script.count(original) != 1:
        raise ValueError('Agent join body has changed')
    script = script.replace(original, """$payload=@{device_id=$DeviceId;hostname=$Hostname}
    $usbPath = Join-Path (Split-Path $PSScriptRoot -Parent) 'Config/UsbCode.txt'
    if (Test-Path -LiteralPath $usbPath -PathType Leaf) {
        $payload['usb_code'] = (Get-Content -LiteralPath $usbPath -Raw -Encoding UTF8).Trim()
    }
    $body = $payload | ConvertTo-Json -Compress""")
    return script.replace('\n', '\r\n').encode('utf-8-sig')


def build(root, origin, usb_code=None):
    stream = BytesIO()
    with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
        if usb_code:
            archive.writestr('DuctTape_시작.bat', '@echo off\r\ncall "%~dp0duct-tape-agent\\InstallAgent.bat"\r\n')
            archive.writestr('사용법.txt', 'USB에 압축을 모두 풀고 DuctTape_시작.bat을 실행하세요.\r\n'
                             '관리자 승인 후 바탕화면 바로가기로 셋업을 시작하세요.\r\n'
                             'USB 코드를 다른 사람과 공유하지 마세요.\r\n'.encode('utf-8-sig'))
            archive.writestr('duct-tape-agent/Config/UsbCode.txt', usb_code)
        files = tuple(dict.fromkeys((*FILES, *module_paths(root/'Config/Applications.json'))))
        for name in files:
            data = (root/name).read_bytes()
            if usb_code and name == 'Scripts/AgentRegistration.ps1':
                data = usb_registration(data)
            archive.writestr('duct-tape-agent/'+name, data)
        archive.writestr('duct-tape-agent/Config/ServerUrl.txt', origin)
        archive.writestr('duct-tape-agent/시작 안내.txt', 'InstallAgent.bat을 실행하세요. 설치 후 바탕화면 바로가기가 생성됩니다.\nOffice/한컴 매체와 라이선스는 별도로 준비하세요.\n')
    return stream.getvalue()
