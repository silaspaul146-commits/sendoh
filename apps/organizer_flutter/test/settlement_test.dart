import 'package:sendoh_organizer/core/device_lock.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sendoh_organizer/core/api.dart';
import 'package:sendoh_organizer/design/design.dart';
import 'package:sendoh_organizer/features/collections/settlement.dart';

class SettlementApi extends SendohApi {
  SettlementApi() : super('https://example.invalid', 'session');
  final posts = <String>[];
  final keys = <String?>[];
  Map<String, dynamic>? settlement;
  Map<String, dynamic> beneficiary = {
    'participant_id': null,
    'name': 'Daniel',
    'is_you': true
  };

  Map<String, dynamic> overview() => {
        'collection_status': settlement == null ? 'ACTIVE' : 'CLOSED',
        'raised': {
          'mobile_money': 48000,
          'cash': 6000,
          'total': 54000,
          'target': 50000,
          'target_reached': true,
          'pending_count': 0
        },
        'blockers': [],
        'quote': settlement == null
            ? {
                'mobile_money': 48000,
                'provider_fees': '960',
                'sendoh_fee': 480,
                'payout_cost': 0,
                'fees_total': 1440,
                'payout_amount': 46560,
                'cash': 6000
              }
            : null,
        'destination': {'method': 'MTN', 'masked': '••• 123'},
        'beneficiary': beneficiary,
        'settlement': settlement,
      };

  @override
  Future<dynamic> request(String path,
      {Map<String, dynamic>? body, String? key, bool retry = true}) async {
    if (body != null) {
      posts.add(path);
      keys.add(key);
    }
    if (path.endsWith('/settlement') && body != null) {
      settlement = {
        'id': 'abcdef12-0000',
        'reference': 'abcdef12-0000',
        'state': 'SENDING',
        'payout_amount': 46560,
        'method': 'MTN',
        'destination': '••• 123',
      };
    }
    return overview();
  }
}

void main() {
  // The phone's own lock is not in tests; approve it, as the owner would.
  setUp(() => paymentUnlock = (_) async => true);
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));
  pricedTests();

  testWidgets('Review leads with what reaches the phone, then sends once',
      (tester) async {
    final api = SettlementApi();
    await tester.pumpWidget(MaterialApp(
        theme: sendohTheme(),
        home: SettlementScreen(
            api: api, collectionId: 'c1', collectionName: 'Family Trip')));
    await tester.pumpAndSettle();
    expect(find.text('You receive'), findsOneWidget);
    expect(find.text('46,560 FCFA'), findsWidgets); // headline and Payout row
    expect(find.text('MTN MoMo ••• 123'), findsOneWidget);
    // The arithmetic is shown in full before approval.
    for (final row in [
      'Group total',
      'Cash already with you',
      'Confirmed Mobile Money',
      'MeSomb fees, already deducted',
      'Sendoh settlement fee',
      'Payout'
    ]) {
      await tester.scrollUntilVisible(find.text(row), 100,
          scrollable: find.byType(Scrollable).first);
      expect(find.text(row), findsOneWidget);
    }

    await tester.scrollUntilVisible(find.text('Close and send'), 100,
        scrollable: find.byType(Scrollable).first);
    await tester.ensureVisible(find.text('Close and send'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Close and send'));
    await tester.pump();
    await tester.pump();
    expect(find.text('Sending to MTN MoMo'), findsOneWidget);
    // Two events: closed now, payout still sending.
    expect(
        find.text('Collection closed · no new contributions'), findsOneWidget);
    expect(find.text('Payout sending'), findsOneWidget);
    expect(find.text('MTN MoMo ••• 123'), findsOneWidget);
    // No second Send while the payout is unresolved.
    expect(find.text('Close and send'), findsNothing);
    expect(api.posts.where((p) => p.endsWith('/settlement')).length, 1);
    expect(api.keys.first, isNotNull);
  });

  testWidgets('Member share shows Mobile Money and recorded cash separately',
      (tester) async {
    final api = SettlementApi();
    await tester.pumpWidget(MaterialApp(
        theme: sendohTheme(),
        home: Scaffold(
            body: MemberShareCard(api: api, item: {
          'collection_id': 'c1',
          'expected_amount': 5000,
          'collection': {
            'status': 'SETTLED',
            'organizer_name': 'Daniel',
          },
          'contribution_summary': {
            'position': {
              'state': 'FULFILLED',
              'membership': 'ACCEPTED',
              'confirmed_amount': 4000,
              'pending_amount': 0,
              'cash_amount': 1000,
              'expected_amount': 5000,
              'remaining_amount': 0,
            }
          },
        }))));
    expect(find.text('Your 5,000 FCFA share is paid'), findsOneWidget);
    expect(find.text('4,000 FCFA'), findsOneWidget);
    expect(find.text('Cash recorded by Daniel'), findsOneWidget);
    expect(find.text('Settlement delivered to Daniel.'), findsOneWidget);
    await tester.tap(find.text('Flag a cash error'));
    await tester.pumpAndSettle();
    expect(find.text('Daniel has been told'), findsOneWidget);
    expect(api.posts, ['/collections/c1/cash/flag']);
  });

  Map<String, dynamic> collection(String status, {bool recurring = false}) => {
        'status': status,
        'recurring': recurring,
        'round': 2,
        'target_amount': 50000,
        'totals': {
          'environment': 'SANDBOX',
          'confirmed_amount': 48000,
          'pending_amount': 0,
          'cash_amount': 6000,
          'target_amount': 50000,
        },
      };

  Future<void> summary(WidgetTester tester, Map<String, dynamic> data) =>
      tester.pumpWidget(MaterialApp(
          theme: sendohTheme(),
          home: Scaffold(
              body: SingleChildScrollView(
                  child: SettlementSummary(
                      data: data,
                      onReview: () {},
                      onEditCash: () {},
                      onNextRound: () {})))));

  testWidgets('Collection page shows raised, split, and Target reached',
      (tester) async {
    await summary(tester, collection('ACTIVE'));
    expect(find.text('54,000 FCFA raised'), findsOneWidget);
    expect(find.text('48,000 FCFA'), findsOneWidget);
    expect(find.text('6,000 FCFA'), findsOneWidget);
    expect(find.text('Target reached'), findsOneWidget);
    expect(find.text('Review settlement'), findsOneWidget);
    expect(find.text('Start next round'), findsNothing);
  });

  testWidgets('Start next round only on a settled recurring collection',
      (tester) async {
    await summary(tester, collection('SETTLED', recurring: true));
    expect(find.text('Round 2'), findsOneWidget);
    expect(find.text('Start next round'), findsOneWidget);
    expect(find.text('Edit cash records'), findsNothing);
    await summary(tester, collection('SETTLED'));
    expect(find.text('Start next round'), findsNothing);
  });

  testWidgets('A round paid to a member says who receives it', (tester) async {
    final api = SettlementApi()
      ..beneficiary = {
        'participant_id': 'p2',
        'name': 'Aïcha',
        'is_you': false
      };
    await tester.pumpWidget(MaterialApp(
        theme: sendohTheme(),
        home: SettlementScreen(
            api: api, collectionId: 'c1', collectionName: 'Njangi')));
    await tester.pumpAndSettle();
    expect(find.text('Aïcha receives'), findsOneWidget);
    expect(find.text('Change who receives'), findsOneWidget);
    await tester.tap(find.text('Close and send'));
    await tester.pump();
    await tester.pump();
    expect(find.text('Sending to Aïcha'), findsOneWidget);
  });
}

/// A collection priced with the 2026-12 model: only the payout fee is left.
class PricedSettlementApi extends SettlementApi {
  @override
  Map<String, dynamic> overview() => {
        ...super.overview(),
        'raised': {
          'mobile_money': 202040,
          'cash': 0,
          'total': 202040,
          'target': 202040,
          'target_reached': true,
          'pending_count': 0
        },
        'quote': {
          'mobile_money': 202040,
          'payout_provider_fee': 2021,
          'payout_sendoh_fee': 0,
          'fees_total': 2021,
          'payout_amount': 200019,
          'cash': 0,
          'pricing_version': '2026-12-v1'
        },
      };
}

void pricedTests() {
  testWidgets('Priced collection: only the payout fee, organizer made whole',
      (tester) async {
    FlutterSecureStorage.setMockInitialValues({});
    await tester.pumpWidget(MaterialApp(
        theme: sendohTheme(),
        home: SettlementScreen(
            api: PricedSettlementApi(),
            collectionId: 'c1',
            collectionName: 'Kribi trip')));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.text('200,019 FCFA'), findsWidgets);
    expect(find.text('Mobile Money fee for sending'), findsOneWidget);
    expect(find.text('− 2,021 FCFA'), findsOneWidget);
    expect(find.text('Sendoh settlement fee'), findsNothing);
  });
}
