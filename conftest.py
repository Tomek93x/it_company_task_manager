import pytest

from catalog.tests.factories import WorkerFactory


@pytest.fixture
def worker(db):
    return WorkerFactory(username="jan")


@pytest.fixture
def client_logged(client, worker):
    client.force_login(worker)
    return client
