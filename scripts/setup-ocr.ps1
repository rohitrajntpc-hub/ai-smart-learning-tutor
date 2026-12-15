. "$PSScriptRoot\common.ps1"

$target = Join-Path $Root 'data\tessdata'
New-Item -ItemType Directory -Force -Path $target | Out-Null
$hashes = @{
    eng = '7D4322BD2A7749724879683FC3912CB542F19906C83BCC1A52132556427170B2'
    hin = '4C73FFC59D497C186B19D1E90F5D721D678EA6B2E277B719BEE4E2AF12271825'
}
foreach ($language in $hashes.Keys) {
    $file = Join-Path $target "$language.traineddata"
    if ((Test-Path -LiteralPath $file) -and (Get-FileHash -LiteralPath $file).Hash -eq $hashes[$language]) { continue }
    $staged = "$file.part"
    try {
        Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/$language.traineddata" -OutFile $staged -TimeoutSec 45
        if ((Get-FileHash -LiteralPath $staged).Hash -ne $hashes[$language]) { throw "OCR data checksum failed for $language." }
        Move-Item -LiteralPath $staged -Destination $file -Force
    } finally {
        if (Test-Path -LiteralPath $staged) { Remove-Item -LiteralPath $staged }
    }
}
Write-Host 'English and Hindi OCR data are ready.'
