# Copyright (c) 2026 JQ.
#
# DailyScraper - https://dailyscraper.com
# Source: https://github.com/quoterbox/dailyscraper
#
# SPDX-License-Identifier: MIT

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from dailyscraper.app.cli import main
from dailyscraper.app.scaffold import create_project


def test_outside_a_project_the_error_says_where_to_run(
    scenario_workspace: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.chdir(scenario_workspace)

    code = main(["run", "shop"])

    error = capsys.readouterr().err
    assert code == 2
    assert error.startswith("Error: configuration directory")
    assert "project folder" in error and "Traceback" not in error


def test_an_unknown_package_is_named_with_the_ones_there(
    scenario_workspace: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    project = scenario_workspace / "work"
    create_project(project)
    shutil.copytree(project / "config/development", project / "config/testing")
    monkeypatch.chdir(project)

    code = main(["run", "no_such_scraper"])

    error = capsys.readouterr().err
    assert code == 2
    assert "no scraper package 'no_such_scraper'" in error
    assert "Packages there: example_catalog" in error
    assert "project folder" in error
