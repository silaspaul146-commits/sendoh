import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sendoh_organizer/core/api.dart';
import 'package:sendoh_organizer/core/device_lock.dart';
import 'package:sendoh_organizer/features/account/signed_in_phones.dart';

class PhonesApi extends SendohApi {
  PhonesApi() : super('https://example.invalid', 's');
  final posted = <String>[];
  List<Map<String, dynamic>> phones = [
    {
      'id': 'f1',
      'name': 'Tecno Spark 20',
      'platform': 'android',
      'last_active_at': 0,
      'current': true
    },
    {
      'id': 'f2',
      'name': 'Galaxy A15',
      'platform': 'android',
      'last_active_at': DateTime.now().millisecondsSinceEpoch ~/ 1000 - 7200,
      'current': false
    },
  ];
  @override
  Future<dynamic> request(String path,
      {Map<String, dynamic>? body, String? key, bool retry = true}) async {
    if (body != null) {
      posted.add(path);
      phones = phones.where((p) => p['current'] == true).toList();
      return {'signed_out': 1};
    }
    return {'devices': phones};
  }
}

void main() {
  testWidgets('lists the phones, marks this one, signs out the others',
      (tester) async {
    final api = PhonesApi();
    await tester.pumpWidget(MaterialApp(home: SignedInPhonesScreen(api: api)));
    await tester.pumpAndSettle();
    expect(find.text('Tecno Spark 20'), findsOneWidget);
    expect(find.text('This phone'), findsOneWidget);
    expect(find.text('Galaxy A15'), findsOneWidget);
    expect(find.text('Active 2 h ago'), findsOneWidget);
    // Only the other phone has a Sign out button.
    expect(find.widgetWithText(TextButton, 'Sign out'), findsOneWidget);

    await tester.tap(find.text('Sign out of all other phones'));
    await tester.pumpAndSettle();
    expect(find.text('Sign out of all other phones?'), findsOneWidget);
    await tester.tap(find.text('Sign out all'));
    await tester.pumpAndSettle();
    expect(api.posted, ['/me/devices/sign-out-others']);
    expect(find.text('Galaxy A15'), findsNothing);
    expect(find.text('Sign out of all other phones'), findsNothing);
  });

  testWidgets('a phone with no lock support still pays', (tester) async {
    // No local_auth or storage plugin in tests: nothing to ask, so it goes ahead.
    expect(
        await tester.runAsync(() => confirmWithDevice('Confirm your payment')),
        isTrue);
  });
}
