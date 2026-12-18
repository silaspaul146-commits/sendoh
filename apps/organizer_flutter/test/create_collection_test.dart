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
}
