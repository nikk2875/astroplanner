"""CLI entry point: fetch, plan commands."""

from __future__ import annotations

import logging

import click

logger = logging.getLogger(__name__)


@click.group()
def cli() -> None:
    """AstroPlanner - Plan your astronomy observation sessions."""


@cli.command()
@click.option("--clear", is_flag=True, help="Drop existing tables before inserting")
@click.option(
    "--catalog",
    type=click.Choice(["dso", "double_stars"]),
    default=None,
    help="Fetch only this catalog type (default: both)",
)
def fetch(clear: bool, catalog: str | None) -> None:
    """Download astronomical catalogs and populate the SQLite database."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    from astroplanner.fetch import fetch_catalogs

    fetch_catalogs(clear=clear, catalog_type=catalog)


@cli.command()
@click.option(
    "--config",
    "config_path",
    default="input.yaml",
    help="Path to input YAML config file",
)
@click.option(
    "--output",
    "output_path",
    default="output.md",
    help="Path for output markdown file (default: output.md)",
)
def plan(config_path: str, output_path: str) -> None:
    """Plan observation session and generate target list."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    from astroplanner.planner import plan_session

    plan_session(config_path=config_path, output_path=output_path)


if __name__ == "__main__":
    cli()
