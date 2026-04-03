$ErrorActionPreference = 'Stop'

Write-Host "Running post-provision hook..."

$resourceGroup = azd env get-value AZURE_RESOURCE_GROUP
$speechName = azd env get-value AZURE_SPEECH_NAME
$foundryName = azd env get-value AI_PROJECT_NAME
$modelDeployment = azd env get-value AZURE_AI_MODEL_DEPLOYMENT_NAME

Write-Host "VoiceAssist deployment completed"
Write-Host "  Resource Group: $resourceGroup"
Write-Host "  Speech Account: $speechName"
Write-Host "  Foundry Account: $foundryName"
Write-Host "  Model Deployment: $modelDeployment"
Write-Host ""
Write-Host "Environment values are available through 'azd env get-values'"
Write-Host "You can now run: python cli.py synthesize \"Hello from VoiceAssist\" --play"
