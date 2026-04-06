import logging

from azure.identity import (
    AzureCliCredential,
    AzureDeveloperCliCredential,
    ChainedTokenCredential,
    ManagedIdentityCredential,
)

logger = logging.getLogger(__name__)


async def get_azure_credential() -> ChainedTokenCredential:
    return ChainedTokenCredential(
        AzureCliCredential(),
        AzureDeveloperCliCredential(),
        ManagedIdentityCredential(),
    )
