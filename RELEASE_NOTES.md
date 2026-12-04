# v0.6.0

## Export limit controller

- While limiting, the controller raises the export limit when battery discharge exceeds the configured threshold. This lets solar generation cover more of the house load. Existing threshold values carry over.
- Grid-import and battery-discharge feedback each require a new report from the corresponding meter before they can raise the limit again. House-load floor increases and restores still apply immediately.
- The optional **Only start limiting when the battery is full** setting requires a battery charge sensor and delays curtailment until the battery reaches the configured state-of-charge level. It defaults to off.

## Installation

- The installation guide shows how to find **Sungrow export limit** in the Home Assistant Marketplace on Home Assistant 2026.11 and newer, including how to add it from a GitHub link. It also covers HACS on older supported versions and manual installation. See [PR #1](https://github.com/luizbon/ha-sungrow-export-limit/pull/1).
