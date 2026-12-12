"""Server tests run on the mock evening, set here before server.main is imported (its module-level
`app` reads MP_STATE): the older tests check the mock's curves and boosts, and it starts at once.
Tests of the sim source ask for it: create_app(source="sim") (server/tests/test_sim_evening.py)."""
import os

os.environ["MP_STATE"] = "mock"
