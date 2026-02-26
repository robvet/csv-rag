from azure.storage.blob import BlobServiceClient
from azure.identity import DefaultAzureCredential

client = BlobServiceClient(account_url='https://model0fusion0stor.blob.core.windows.net', credential=DefaultAzureCredential())
container = client.get_container_client('music-csv-container')
print("BLOBS IN CONTAINER:")
for b in container.list_blobs():
    print(b.name)
