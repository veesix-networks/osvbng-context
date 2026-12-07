# Copyright 2026 The osvbng Authors
# Licensed under the GNU Affero General Public License v3.0 or later.
# SPDX-License-Identifier: AGPL-3.0-or-later

.PHONY: check
check:
	./scripts/check-index.sh
	./scripts/check-ledger.sh
