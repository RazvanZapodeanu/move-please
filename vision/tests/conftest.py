def pytest_configure(config):
    # slow = needs torch + LWCC weights; skip with: pytest vision/ -m "not slow"
    config.addinivalue_line("markers", "slow: loads the CV model (seconds per test)")
