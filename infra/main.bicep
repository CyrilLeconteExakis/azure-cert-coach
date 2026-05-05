// infra/main.bicep
// ─────────────────────────────────────────────────────────────
// Infrastructure Azure Cert Coach – Architecture full Azure
//
// Services déployés :
//   - Azure OpenAI (GPT-4o + text-embedding-3-large)
//   - Azure AI Search (index hybride)
//   - Azure Blob Storage (documents sources)
//   - Azure Key Vault (secrets, accès via Managed Identity)
//   - Azure Container Registry (images Docker)
//   - Azure Container Apps Environment + Container App (UI)
//   - Azure Container Apps Job (scraper MS Learn → Blob Storage)
//   - Azure Machine Learning Workspace (clustering + fine-tuning)
//   - Application Insights + Log Analytics Workspace
//
// Usage :
//   az group create -n rg-cert-coach -l westeurope
//   az deployment group create \
//     -g rg-cert-coach \
//     -f infra/main.bicep \
//     --parameters @infra/main.bicepparam
// ─────────────────────────────────────────────────────────────

@description('Préfixe utilisé pour nommer toutes les ressources')
param prefix string = 'certcoach'

@description('Région Azure de déploiement')
param location string = resourceGroup().location

@description('SKU Azure AI Search')
@allowed(['free', 'basic', 'standard'])
param searchSku string = 'basic'

@description('Nom du déploiement GPT-4o')
param chatDeploymentName string = 'gpt-4o'

@description('Nom du déploiement Embeddings')
param embedDeploymentName string = 'text-embedding-3-large'

@description('Nom de l\'image dans ACR pour le Container App UI')
param appImageName string = 'cert-coach-app:latest'

@description('Nom de l\'image dans ACR pour le Container Apps Job scraper')
param scraperImageName string = 'scraper-job:latest'

// ── Variables ─────────────────────────────────────────────────
var suffix          = uniqueString(resourceGroup().id)
var openAiName      = '${prefix}-oai-${suffix}'
var searchName      = '${prefix}-search-${suffix}'
var storageName     = '${prefix}st${suffix}'
var keyVaultName    = '${prefix}-kv-${suffix}'
var acrName         = '${prefix}acr${suffix}'               // pas de tiret dans les noms ACR
var acaEnvName      = '${prefix}-acaenv-${suffix}'
var appName         = '${prefix}-ui'
var scraperJobName  = '${prefix}-scraper-job'
var mlWorkspaceName = '${prefix}-mlws-${suffix}'
var mlStorageName   = '${prefix}mlst${suffix}'
var appInsName      = '${prefix}-appi-${suffix}'
var lawName         = '${prefix}-law-${suffix}'


// ════════════════════════════════════════════════════════════
// OBSERVABILITÉ
// ════════════════════════════════════════════════════════════

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: lawName
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsName
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
  }
}


// ════════════════════════════════════════════════════════════
// AZURE OPENAI
// ════════════════════════════════════════════════════════════

resource openAi 'Microsoft.CognitiveServices/accounts@2024-04-01-preview' = {
  name: openAiName
  location: location
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    publicNetworkAccess: 'Enabled'
    customSubDomainName: openAiName
  }
}

resource chatDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-04-01-preview' = {
  parent: openAi
  name: chatDeploymentName
  sku: { name: 'GlobalStandard', capacity: 10 }
  properties: {
    model: { format: 'OpenAI', name: 'gpt-4o', version: '2024-11-20' }
  }
}

resource embedDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-04-01-preview' = {
  parent: openAi
  name: embedDeploymentName
  dependsOn: [chatDeployment]
  sku: { name: 'Standard', capacity: 50 }
  properties: {
    model: { format: 'OpenAI', name: 'text-embedding-3-large', version: '1' }
  }
}


// ════════════════════════════════════════════════════════════
// AZURE AI SEARCH
// ════════════════════════════════════════════════════════════

resource aiSearch 'Microsoft.Search/searchServices@2024-03-01-preview' = {
  name: searchName
  location: location
  sku: { name: searchSku }
  properties: {
    replicaCount: 1
    partitionCount: 1
    publicNetworkAccess: 'Enabled'
    semanticSearch: 'free'
  }
}


// ════════════════════════════════════════════════════════════
// AZURE BLOB STORAGE
// ════════════════════════════════════════════════════════════

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource docsContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'cert-documents'
  properties: { publicAccess: 'None' }
}


// ════════════════════════════════════════════════════════════
// AZURE CONTAINER REGISTRY
// ════════════════════════════════════════════════════════════

resource acr 'Microsoft.ContainerRegistry/registries@2023-11-01-preview' = {
  name: acrName
  location: location
  sku: { name: 'Basic' }
  properties: {
    adminUserEnabled: false   // on utilise Managed Identity, pas l'admin user
    publicNetworkAccess: 'Enabled'
  }
}


// ════════════════════════════════════════════════════════════
// AZURE KEY VAULT
// Stocke les endpoints et clés → récupérés par les Container Apps
// via leur Managed Identity (rôle Key Vault Secrets User)
// ════════════════════════════════════════════════════════════

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  properties: {
    sku: { family: 'A', name: 'standard' }
    tenantId: subscription().tenantId
    enableRbacAuthorization: true    // RBAC plutôt qu'Access Policies (best practice)
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

// Secrets pré-créés avec les valeurs issues des ressources déployées
resource secretOpenAiEndpoint 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'azure-openai-endpoint'
  properties: { value: openAi.properties.endpoint }
}

resource secretOpenAiKey 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'azure-openai-api-key'
  properties: { value: openAi.listKeys().key1 }
}

resource secretSearchEndpoint 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'azure-search-endpoint'
  properties: { value: 'https://${aiSearch.name}.search.windows.net' }
}

resource secretSearchKey 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'azure-search-api-key'
  properties: { value: aiSearch.listAdminKeys().primaryKey }
}

resource secretAppInsights 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'appinsights-connection-string'
  properties: { value: appInsights.properties.ConnectionString }
}

resource secretStorageConnStr 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'azure-storage-connection-string'
  properties: { value: 'DefaultEndpointsProtocol=https;AccountName=${storage.name};AccountKey=${storage.listKeys().keys[0].value};EndpointSuffix=core.windows.net' }
}


// ════════════════════════════════════════════════════════════
// AZURE CONTAINER APPS ENVIRONMENT
// ════════════════════════════════════════════════════════════

resource acaEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: acaEnvName
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalytics.properties.customerId
        sharedKey: logAnalytics.listKeys().primarySharedKey
      }
    }
  }
}


// ════════════════════════════════════════════════════════════
// CONTAINER APP – Interface utilisateur Streamlit
//
// Pattern :
//   - System-Assigned Managed Identity
//   - Rôle "Key Vault Secrets User" assigné pour lire les secrets
//   - Rôle "AcrPull" pour puller l'image depuis ACR
//   - Scale-to-zero (0 réplicas si pas de trafic)
// ════════════════════════════════════════════════════════════

resource certCoachApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: appName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    environmentId: acaEnv.id
    configuration: {
      ingress: {
        external: true
        targetPort: 8501     // port par défaut de Streamlit
        transport: 'http'
      }
      registries: [
        {
          server: acr.properties.loginServer
          identity: 'system'   // pull via Managed Identity, pas de mot de passe
        }
      ]
      // Les secrets sont référencés depuis Key Vault via l'URI du secret
      // Exemple : secretRef → variable d'environnement dans le container
      secrets: [
        {
          name: 'openai-endpoint'
          keyVaultUrl: secretOpenAiEndpoint.properties.secretUri
          identity: 'system'
        }
        {
          name: 'openai-key'
          keyVaultUrl: secretOpenAiKey.properties.secretUri
          identity: 'system'
        }
        {
          name: 'search-endpoint'
          keyVaultUrl: secretSearchEndpoint.properties.secretUri
          identity: 'system'
        }
        {
          name: 'search-key'
          keyVaultUrl: secretSearchKey.properties.secretUri
          identity: 'system'
        }
        {
          name: 'appinsights-cs'
          keyVaultUrl: secretAppInsights.properties.secretUri
          identity: 'system'
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'cert-coach-ui'
          image: '${acr.properties.loginServer}/${appImageName}'
          resources: { cpu: '0.5', memory: '1Gi' }
          env: [
            { name: 'AZURE_OPENAI_ENDPOINT',              secretRef: 'openai-endpoint' }
            { name: 'AZURE_OPENAI_API_KEY',               secretRef: 'openai-key' }
            { name: 'AZURE_OPENAI_CHAT_DEPLOYMENT',       value: chatDeploymentName }
            { name: 'AZURE_OPENAI_EMBED_DEPLOYMENT',      value: embedDeploymentName }
            { name: 'AZURE_SEARCH_ENDPOINT',              secretRef: 'search-endpoint' }
            { name: 'AZURE_SEARCH_API_KEY',               secretRef: 'search-key' }
            { name: 'AZURE_SEARCH_INDEX_NAME',            value: 'azure-cert-knowledge' }
            { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', secretRef: 'appinsights-cs' }
          ]
        }
      ]
      scale: {
        minReplicas: 0    // scale-to-zero la nuit
        maxReplicas: 2
        rules: [
          {
            name: 'http-scaling'
            http: { metadata: { concurrentRequests: '10' } }
          }
        ]
      }
    }
  }
}


// ════════════════════════════════════════════════════════════
// CONTAINER APPS JOB – Scraper MS Learn → Blob Storage
//
// Exécution manuelle ou sur schedule cron
// Image dédiée : src/scraper/Dockerfile
// ════════════════════════════════════════════════════════════

resource scraperJob 'Microsoft.App/jobs@2024-03-01' = {
  name: scraperJobName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    environmentId: acaEnv.id
    configuration: {
      triggerType: 'Schedule'   // cron : ex. tous les lundis à 2h
      scheduleTriggerConfig: {
        cronExpression: '0 2 * * 1'   // tous les lundis à 02:00 UTC
        parallelism: 1
        replicaCompletionCount: 1
      }
      replicaTimeout: 3600      // 1h max
      replicaRetryLimit: 1
      registries: [
        {
          server: acr.properties.loginServer
          identity: 'system'
        }
      ]
      secrets: [
        { name: 'storage-conn-str', keyVaultUrl: secretStorageConnStr.properties.secretUri, identity: 'system' }
      ]
    }
    template: {
      containers: [
        {
          name: 'scraper-job'
          image: '${acr.properties.loginServer}/${scraperImageName}'
          command: ['python', 'scraper.py']
          resources: { cpu: '0.5', memory: '1Gi' }
          env: [
            { name: 'AZURE_STORAGE_CONNECTION_STRING', secretRef: 'storage-conn-str' }
            { name: 'BLOB_CONTAINER_NAME',             value: 'cert-documents' }
          ]
        }
      ]
    }
  }
}


// ════════════════════════════════════════════════════════════
// AZURE MACHINE LEARNING WORKSPACE
// Tracking des expériences clustering et fine-tuning
// ════════════════════════════════════════════════════════════

// Compte de stockage dédié à Azure ML (separate from docs storage)
resource mlStorage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: mlStorageName
  location: location
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource mlWorkspace 'Microsoft.MachineLearningServices/workspaces@2024-04-01' = {
  name: mlWorkspaceName
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    friendlyName: 'Azure Cert Coach – ML Workspace'
    storageAccount: mlStorage.id
    keyVault: keyVault.id
    applicationInsights: appInsights.id
    publicNetworkAccess: 'Enabled'
  }
}


// ════════════════════════════════════════════════════════════
// RBAC – Managed Identities → Key Vault + ACR
//
// Concept clé : on n'utilise jamais l'admin user d'ACR ni les
// Access Policies de Key Vault. Tout passe par des rôles RBAC.
// ════════════════════════════════════════════════════════════

var kvSecretsUserRoleId      = '4633458b-17de-408a-b874-0445c86b69e6'  // Key Vault Secrets User
var acrPullRoleId            = '7f951dda-4ed3-4680-a7ca-43fe172d538d'  // AcrPull
var storageBlobContribRoleId = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'  // Storage Blob Data Contributor

// App UI → Key Vault
resource appKvRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(keyVault.id, certCoachApp.id, kvSecretsUserRoleId)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', kvSecretsUserRoleId)
    principalId: certCoachApp.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// App UI → ACR
resource appAcrRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, certCoachApp.id, acrPullRoleId)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleId)
    principalId: certCoachApp.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// Scraper Job → Key Vault
resource scraperJobKvRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(keyVault.id, scraperJob.id, kvSecretsUserRoleId)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', kvSecretsUserRoleId)
    principalId: scraperJob.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// Scraper Job → ACR
resource scraperJobAcrRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, scraperJob.id, acrPullRoleId)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleId)
    principalId: scraperJob.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// Scraper Job → Blob Storage (écriture des fichiers scrapés)
resource scraperJobStorageRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, scraperJob.id, storageBlobContribRoleId)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobContribRoleId)
    principalId: scraperJob.identity.principalId
    principalType: 'ServicePrincipal'
  }
}


// ════════════════════════════════════════════════════════════
// OUTPUTS
// ════════════════════════════════════════════════════════════

output appUrl              string = 'https://${certCoachApp.properties.configuration.ingress.fqdn}'
output acrLoginServer      string = acr.properties.loginServer
output keyVaultName        string = keyVault.name
output openAiEndpoint      string = openAi.properties.endpoint
output searchEndpoint      string = 'https://${aiSearch.name}.search.windows.net'
output storageAccountName  string = storage.name
output mlWorkspaceName     string = mlWorkspace.name
output appPrincipalId      string = certCoachApp.identity.principalId
output scraperJobPrincipalId string = scraperJob.identity.principalId
