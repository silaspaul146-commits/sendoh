import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sendoh_organizer/core/api.dart';
import 'package:sendoh_organizer/design/design.dart';
import 'package:sendoh_organizer/features/collections/create_collection.dart';
import 'package:sendoh_organizer/main.dart' show apiProvider;

/// Answers like the server's pricing (200,000 from 20 → 10,102 each).
class CreateApi extends SendohApi {
  CreateApi() : super('https://example.invalid', 's');
  final previews = <Map<String, dynamic>>[];
  Map<String, dynamic>? created;
  @override
  Future<dynamic> request(String path,
      {Map<String, dynamic>? body, String? key, bool retry = true}) async {
    if (path == '/pricing/preview') {
      previews.add(body!);
      if (body['kind'] == 'split') {
        return {
          'share': 10102,
          'receives': 200019,
          'contribution': {
            'share': 10102,
            'collection_fee': 203,
            'sendoh_fee': 81,
            'fees': 284,
            'total': 10386
          }
        };
      }
      if (body['kind'] == 'asked_many') {
        final asks = (body['amounts'] as List)
            .map((a) => ((a as int) * 10000 + 9899) ~/ 9900)
            .toList();
        return {
          'asks': asks,
          'total_asked': asks.fold<int>(0, (a, b) => a + b),
        };
      }
      return {
        'wanted': body['amount'],
        'ask': 5051,
        'contribution': {'collection_fee': 102, 'sendoh_fee': 41, 'fees': 143}
      };
    }
    if (path == '/collections') {
      created = body;
      return {'id': 'c1', ...body!};
    }
    throw ApiException(404, 'Not here');
  }
}

Widget host(CreateApi api) => ProviderScope(
    overrides: [apiProvider.overrideWithValue(api)],
    child: MaterialApp(theme: sendohTheme(), home: const CreateCollection()));

Finder get list => find
    .descendant(of: find.byType(ListView), matching: find.byType(Scrollable))
    .first;

Future<void> tapText(WidgetTester tester, String text) async {
  await tester.scrollUntilVisible(find.text(text), 80, scrollable: list);
  await tester.tap(find.text(text));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('same amount for everyone: the server sets the share',
      (tester) async {
    tester.view.physicalSize = const Size(1080, 3600);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final api = CreateApi();
    await tester.pumpWidget(host(api));
    await tester.enterText(find.byType(TextFormField).first, 'Kribi trip');
    await tapText(tester, 'Continue');

    expect(find.text('How should people give?'), findsOneWidget);
    await tapText(tester, 'Same amount for everyone');
    await tester.enterText(find.byType(TextFormField).first, '200000');
    for (var i = 0; i < 10; i++) {
      await tester.tap(find.byTooltip('More people'));
      await tester.pump();
    }
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();

    expect(api.previews.last,
        {'kind': 'split', 'amount': 200000, 'people': 20});
    await tester.scrollUntilVisible(find.text('10,102 FCFA'), 100,
        scrollable: list);
    expect(find.text('10,102 FCFA'), findsOneWidget);
    expect(find.text('200,000 FCFA'), findsOneWidget);
    // Fees are one tap away, never the focus.
    expect(find.textContaining('284'), findsNothing);
    await tapText(tester, 'Fee details');
    await tester.scrollUntilVisible(
        find.textContaining('Mobile Money 203 FCFA'), 100,
        scrollable: list);
    expect(find.textContaining('Mobile Money 203 FCFA'), findsOneWidget);

    await tapText(tester, 'Continue');
    await tapText(tester, 'Continue');
    expect(find.text('Check and create'), findsOneWidget);
    await tapText(tester, 'Create collection');
    expect(api.created!['mode'], 'EXPECTED_TOTAL');
    expect(api.created!['expected_amount'], 10102);
    expect(api.created!['target_amount'], 202040);
    expect(api.created!['recurring'], false);
  });

  testWidgets('any amount needs no share and no fees up front',
      (tester) async {
    final api = CreateApi();
    await tester.pumpWidget(host(api));
    await tester.enterText(find.byType(TextFormField).first, 'Papa Ngono');
    await tapText(tester, 'Continue');
    await tapText(tester, 'Continue');
    await tapText(tester, 'Continue');
    await tapText(tester, 'Create collection');
    expect(api.previews, isEmpty);
    expect(api.created!['mode'], 'ANY_AMOUNT');
    expect(api.created!['expected_amount'], isNull);
  });

  testWidgets('njangi asks each member enough to cover the payout fee',
      (tester) async {
    final api = CreateApi();
    await tester.pumpWidget(host(api));
    await tester.enterText(find.byType(TextFormField).first, 'Mami njangi');
    await tapText(tester, 'Continue');
    await tapText(tester, 'Njangi rounds');
    await tester.enterText(find.byType(TextFormField).first, '5000');
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();
    expect(api.previews.last, {'kind': 'asked', 'amount': 5000});
    await tester.scrollUntilVisible(find.text('5,051 FCFA'), 100,
        scrollable: list);
    expect(find.text('5,051 FCFA'), findsOneWidget);
    await tapText(tester, 'Continue');
    await tapText(tester, 'Continue');
    await tapText(tester, 'Create collection');
    expect(api.created!['recurring'], true);
    expect(api.created!['expected_amount'], 5051);
    expect(api.created!['target_amount'], 50510);
  });

  testWidgets('fits a compact phone with large text', (tester) async {
    tester.view.physicalSize = const Size(320 * 2, 640 * 2);
    tester.view.devicePixelRatio = 2;
    addTearDown(tester.view.reset);
    final api = CreateApi();
    await tester.pumpWidget(MediaQuery(
        data: const MediaQueryData(
            size: Size(320, 640), textScaler: TextScaler.linear(1.4)),
        child: host(api)));
    await tester.enterText(find.byType(TextFormField).first, 'Kribi trip');
    await tapText(tester, 'Continue');
    await tapText(tester, 'Same amount for everyone');
    expect(tester.takeException(), isNull);
  });

  testWidgets('a different amount for each person: elders give more',
      (tester) async {
    tester.view.physicalSize = const Size(1080, 3600);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final api = CreateApi();
    await tester.pumpWidget(host(api));
    await tester.enterText(find.byType(TextFormField).first, 'Mama’s hospital');
    await tapText(tester, 'Continue');
    await tapText(tester, 'A different amount for each person');
    await tapText(tester, 'Continue');
    final fields = find.byType(TextField);
    await tester.enterText(fields.at(0), 'Tonton Paul');
    await tester.enterText(fields.at(1), '20000');
    await tester.tap(find.byTooltip('Add'));
    await tester.pumpAndSettle();
    await tester.enterText(fields.at(0), 'Brenda');
    await tester.enterText(fields.at(1), '5000');
    await tester.tap(find.byTooltip('Add'));
    await tester.pumpAndSettle();
    expect(find.text('20,000 FCFA'), findsOneWidget);
    await tapText(tester, 'Continue');
    expect(api.previews.last, {
      'kind': 'asked_many',
      'amounts': [20000, 5000]
    });
    expect(find.text('20,203 FCFA'), findsOneWidget);
    expect(find.text('25,000 FCFA'), findsOneWidget); // you receive at least
    await tapText(tester, 'Create collection');
    expect(api.created!['participants'], [
      {'name': 'Tonton Paul', 'expected_amount': 20203},
      {'name': 'Brenda', 'expected_amount': 5051},
    ]);
    expect(api.created!['expected_amount'], 5051);
    expect(api.created!['target_amount'], 25254);
  });
}
