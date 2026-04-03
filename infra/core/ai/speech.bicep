@description('Speech resource name')
param speechName string

@description('Deployment location')
param location string

resource speech 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: speechName
  location: location
  sku: {
    name: 'S0'
  }
  kind: 'SpeechServices'
  properties: {
    customSubDomainName: speechName
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: false
    networkAcls: {
      defaultAction: 'Allow'
      virtualNetworkRules: []
      ipRules: []
    }
  }
}

output speechName string = speech.name
output speechRegion string = location
output speechEndpoint string = speech.properties.endpoint
output speechResourceId string = speech.id
