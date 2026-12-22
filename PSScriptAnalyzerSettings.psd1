@{
    # La CLI escribe mensajes en color para una persona: Write-Host es lo adecuado
    ExcludeRules = @('PSAvoidUsingWriteHost')

    Rules        = @{
        # La CLI debe funcionar en Windows PowerShell 5.1 (el de Windows 10) y en PowerShell 7
        PSUseCompatibleSyntax = @{
            Enable         = $true
            TargetVersions = @('5.1', '7.0')
        }
    }
}
