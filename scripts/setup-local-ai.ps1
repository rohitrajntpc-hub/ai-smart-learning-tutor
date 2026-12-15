. "$PSScriptRoot\common.ps1"

if (-not (Test-Path -LiteralPath $VenvPython)) { throw 'Run setup-windows.ps1 first.' }

$assets = @(
    @{ Path = 'data/models/multilingual-e5-small/model_quantized.onnx'; Source = 'https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34f/onnx/model_quantized.onnx?download=true'; Hash = 'F80102D3F2A1229F387D3C81909990D8945513E347B0EAB049F7DE3C6F98C193' },
    @{ Path = 'data/models/multilingual-e5-small/tokenizer.json'; Source = 'https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34f/tokenizer.json?download=true'; Hash = '0B44A9D7B51C3C62626640CDA0E2C2F70FDACDC25BBBD68038369D14EBDF4C39' },
    @{ Path = 'data/models/piper/en_US-lessac-medium.onnx'; Source = 'https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx?download=true'; Hash = '5EFE09E69902187827AF646E1A6E9D269DEE769F9877D17B16B1B46EEAAF019F' },
    @{ Path = 'data/models/piper/hi_IN-pratham-medium.onnx'; Source = 'https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/hi/hi_IN/pratham/medium/hi_IN-pratham-medium.onnx?download=true'; Hash = '169964B0871667F6793416D4B35E97357A68BA1AD01DF8580C28048989EE7693' },
    @{ Path = 'data/models/piper/en_US-lessac-medium.onnx.json'; Source = 'https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json?download=true'; Hash = 'EFE19C417BED055F2D69908248C6BA650FA135BC868B0E6ABB3DA181DAB690A0' },
    @{ Path = 'data/models/piper/hi_IN-pratham-medium.onnx.json'; Source = 'https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/hi/hi_IN/pratham/medium/hi_IN-pratham-medium.onnx.json?download=true'; Hash = 'B68EDD2CD7950DD436314013B7CD12E9699E5A3F6FE5AF5AF94294CF6AA7B9FD' }
)
foreach ($asset in $assets) {
    $destination = Join-Path $Root $asset.Path
    if ((Test-Path -LiteralPath $destination) -and (Get-FileHash -LiteralPath $destination).Hash -eq $asset.Hash) { continue }
    New-Item -Path (Split-Path -Parent $destination) -ItemType Directory -Force | Out-Null
    $staged = "$destination.part"
    try {
        Invoke-Checked { curl.exe -LfsS --retry 2 --max-time 180 $asset.Source -o $staged } "Download failed for $($asset.Path)"
        if ((Get-FileHash -LiteralPath $staged).Hash -ne $asset.Hash) { throw "Model checksum failed for $($asset.Path)." }
        Move-Item -LiteralPath $staged -Destination $destination -Force
    } finally {
        if (Test-Path -LiteralPath $staged) { Remove-Item -LiteralPath $staged }
    }
}

Invoke-Checked { & $VenvPython -m pip install --only-binary=:all: -r (Join-Path $Backend 'requirements-local-ai.txt') } 'Local inference dependency installation failed'
Write-Host 'The local search model and both speech voices are ready.'
