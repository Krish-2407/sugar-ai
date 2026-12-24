# Copyright (C) 2026 Sugar Labs, Inc.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Tests that /health does not run a provider generation on every hit."""

from contextlib import asynccontextmanager

import pytest

from app.routes import api


class FakeProvider:
    def __init__(self, model_name="fake-model", healthy=True):
        self.model_name = model_name
        self.healthy = healthy
        self.health_calls = 0

    def get_model_name(self):
        return self.model_name

    async def health_check(self):
        self.health_calls += 1
        return self.healthy


class FakeAgent:
    def __init__(self, provider):
        self.provider = provider

    @asynccontextmanager
    async def use_provider(self):
        yield self.provider


@pytest.fixture(autouse=True)
def clear_health_cache():
    api._health_cache.clear()
    yield
    api._health_cache.clear()


async def test_health_result_is_cached(monkeypatch):
    provider = FakeProvider()
    monkeypatch.setattr(api, "agent", FakeAgent(provider))

    first = await api.health_check()
    second = await api.health_check()

    assert first == second == {
        "status": "healthy",
        "provider": "FakeProvider",
        "model": "fake-model",
    }
    assert provider.health_calls == 1


async def test_health_cache_expires(monkeypatch):
    provider = FakeProvider()
    monkeypatch.setattr(api, "agent", FakeAgent(provider))

    await api.health_check()
    # Age the cached entry past the TTL instead of sleeping.
    for key, (checked_at, payload) in list(api._health_cache.items()):
        api._health_cache[key] = (checked_at - api.HEALTH_CACHE_TTL_SECONDS - 1, payload)
    await api.health_check()

    assert provider.health_calls == 2


async def test_health_cache_is_per_model(monkeypatch):
    provider = FakeProvider()
    monkeypatch.setattr(api, "agent", FakeAgent(provider))
    await api.health_check()

    provider.model_name = "other-model"
    result = await api.health_check()

    assert result["model"] == "other-model"
    assert provider.health_calls == 2
