import unittest

from luna_ai import (
    AIConfigurationError,
    AIRequest,
    AIRoutingError,
    ModelCapabilities,
    ModelOption,
    ModelRouter,
    ProviderRegistry,
    StaticProvider,
)


class ModelRouterTests(unittest.TestCase):
    def make_registry(self):
        registry = ProviderRegistry()
        registry.register(StaticProvider("ollama", [
            ModelOption("ollama", "local-text",
                        ModelCapabilities(local=True, streaming=True),
                        priority=20, estimated_cost_per_million_tokens=0),
            ModelOption("ollama", "local-vision",
                        ModelCapabilities(local=True, vision=True),
                        priority=30, estimated_cost_per_million_tokens=0),
        ]))
        registry.register(StaticProvider("openrouter", [
            ModelOption("openrouter", "free-cloud",
                        ModelCapabilities(streaming=True),
                        priority=10, estimated_cost_per_million_tokens=0),
            ModelOption("openrouter", "paid-vision",
                        ModelCapabilities(vision=True, streaming=True, paid=True),
                        priority=5, estimated_cost_per_million_tokens=1.5),
        ]))
        return registry

    def test_local_is_preferred_when_capable(self):
        selected = ModelRouter(self.make_registry()).select(AIRequest("olá"))
        self.assertEqual((selected.provider, selected.model), ("ollama", "local-text"))

    def test_local_only_never_falls_back_to_cloud(self):
        router = ModelRouter(self.make_registry())
        with self.assertRaises(AIRoutingError):
            router.select(AIRequest("preciso de ferramenta", needs_tools=True, local_only=True))

    def test_paid_model_requires_explicit_permission(self):
        router = ModelRouter(self.make_registry())
        selected = router.select(AIRequest("veja a imagem", needs_vision=True))
        self.assertEqual((selected.provider, selected.model), ("ollama", "local-vision"))
        selected = router.select(AIRequest(
            "veja a imagem", needs_vision=True, allow_paid=True,
            preferred_providers=("openrouter",),
        ))
        self.assertEqual((selected.provider, selected.model), ("openrouter", "paid-vision"))

    def test_preference_does_not_override_capability_or_permission(self):
        router = ModelRouter(self.make_registry())
        selected = router.select(AIRequest(
            "texto", preferred_providers=("openrouter",), allow_paid=False
        ))
        self.assertEqual(selected.model, "free-cloud")
        with self.assertRaises(AIRoutingError):
            router.select(AIRequest(
                "ferramenta", needs_tools=True, preferred_providers=("openrouter",)
            ))

    def test_registry_rejects_identity_mismatch_and_duplicates(self):
        registry = ProviderRegistry()
        registry.register(StaticProvider("local", [
            ModelOption("local", "one", ModelCapabilities(local=True))
        ]))
        with self.assertRaises(AIConfigurationError):
            registry.register(StaticProvider("local", []))

        bad = ProviderRegistry()
        bad.register(StaticProvider("local", [
            ModelOption("other", "wrong-owner")
        ]))
        with self.assertRaises(AIConfigurationError):
            bad.list_models()

    def test_generate_preserves_selected_identity(self):
        router = ModelRouter(self.make_registry())
        response = router.generate(AIRequest("teste", local_only=True))
        self.assertEqual(response.text, "ok")
        self.assertEqual(response.provider, "ollama")
        self.assertEqual(response.model, "local-text")


if __name__ == "__main__":
    unittest.main()
