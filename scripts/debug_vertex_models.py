
import asyncio
import os
import sys

# Add project root to sys.path
sys.path.append(os.getcwd())

from app.services.providers.registry import provider_registry

async def main():
    # Force initialize providers
    from app.services.providers import init_providers
    await init_providers()
    
    enabled_providers = provider_registry.list_enabled_providers()
    print(f"Enabled providers: {[p.name for p in enabled_providers]}")
    
    for provider in enabled_providers:
        if provider.name == 'vertex-gemini':
            print(f"Vertex Gemini supported models: {[m.id for m in provider.supported_models]}")
            for model in provider.supported_models:
                full_id = provider.get_full_model_id(model.id)
                print(f"  Full ID: {full_id}, provider: {provider.name}")

if __name__ == "__main__":
    asyncio.run(main())
