#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."

flutter test test/widget_test.dart \
  test/api_service_models_test.dart \
  test/auth_screens_test.dart \
  test/home_screen_test.dart \
  test/deal_detail_screen_test.dart

flutter test integration_test/app_core_flow_test.dart -d macos
