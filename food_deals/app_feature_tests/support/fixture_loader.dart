import 'dart:convert';
import 'dart:io';

String loadFixture(String fileName) {
  final file = File('app_feature_tests/fixtures/$fileName');
  return file.readAsStringSync();
}

Map<String, dynamic> loadFixtureMap(String fileName) {
  return jsonDecode(loadFixture(fileName)) as Map<String, dynamic>;
}

List<dynamic> loadFixtureList(String fileName) {
  return jsonDecode(loadFixture(fileName)) as List<dynamic>;
}
