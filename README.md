# dependency-pr-shadow-collector

A read-only collector that watches new Dependabot pull requests on 50 public GitHub repositories. For each one it records a prediction from a language model and a prediction from a fixed rule about whether the pull request will be merged unchanged within 14 days. Later it scores both against what happened.

It never posts, comments, labels or opens anything on those repositories, and it does not publish usernames.

## Status

Pre-registered. The design, the repo selection rule, the comparison and what each result would mean are written in [PREREGISTRATION.md](PREREGISTRATION.md) before any outcome exists. The commit time on GitHub is the record of when it was frozen. Collector code is in `collector/` and tested against fakes (`uv run pytest`). Registration entries are in `registry/`. The jobs run on a schedule from a separate private repository, which holds the collected data until it is released. No results yet.

## Licenses

None chosen yet. The data will be published whatever the result. Licenses for the code and the data will be chosen before any data is released.

## About

Maintained by asaulters. The design was worked out with help from Claude (Anthropic). The decisions and the written predictions in the document are mine.
