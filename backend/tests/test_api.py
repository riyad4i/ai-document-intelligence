
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.app.main as main_module


client = TestClient(main_module.app)


def test_home_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "AI Document Intelligence API is running",
        "status": "success"
    }


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "AI Document Intelligence"
    }


def test_database_health_success(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "test_database_connection",
        lambda: "PostgreSQL test version"
    )

    response = client.get("/database-health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "success",
        "database": "connected",
        "version": "PostgreSQL test version"
    }


def test_database_health_failure(monkeypatch):
    def mock_database_failure():
        raise Exception("Database connection failed")

    monkeypatch.setattr(
        main_module,
        "test_database_connection",
        mock_database_failure
    )

    response = client.get("/database-health")

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Database connection failed"
    )
