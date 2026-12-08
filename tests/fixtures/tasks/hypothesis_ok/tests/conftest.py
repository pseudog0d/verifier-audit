from hypothesis import settings

settings.register_profile("verifier", derandomize=True, database=None)
settings.load_profile("verifier")
