import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sendoh_organizer/features/home/home.dart';
import 'package:sendoh_organizer/design/design.dart';

Map<String, dynamic> collection(String name) => {
      'name': name,
      'status': 'ACTIVE',
      'collected_amount': 2500,
      'target_amount': 10000,
      'test_collected_amount': 500,
      'participants': <dynamic>[],
      'organizer_name': 'Sam',
    };

void main() {
  testWidgets('Deck follows drag, settles and opens active collection', (
    tester,
  ) async {
    String? opened;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: CollectionDeck(
            entries: [
              collection('First'),
              collection('Second'),
              collection('Third'),
            ],
            onOpen: (row) => opened = row['name'] as String,
          ),
        ),
      ),
    );
    expect(find.text('1 / 3'), findsNothing);
    final gesture = await tester.startGesture(
      tester.getCenter(find.byType(HomeCollectionCard)),
    );
    await gesture.moveBy(const Offset(-25, 0));
    await gesture.moveBy(const Offset(-70, 0));
    await tester.pump();
    final transform = tester.widget<Transform>(
      find.byKey(const ValueKey('collection-deck-motion')),
    );
    expect(transform.transform.storage[12], lessThan(0));
    await gesture.cancel();
    await tester.pumpAndSettle();
    await tester.drag(find.byType(HomeCollectionCard), const Offset(-240, 0));
    await tester.pumpAndSettle();
    expect(find.text('Second'), findsOneWidget);
    expect(find.text('2 / 3'), findsNothing);
    await tester.tap(find.text('Second'));
    expect(opened, 'Second');
    await tester.drag(find.byType(HomeCollectionCard), const Offset(240, 0));
    await tester.pumpAndSettle();
    expect(find.text('First'), findsOneWidget);
  });

  testWidgets('Deck respects boundaries with reduced motion', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: MediaQuery(
          data: const MediaQueryData(disableAnimations: true),
          child: Scaffold(
            body: CollectionDeck(entries: [collection('Only')], onOpen: (_) {}),
          ),
        ),
      ),
    );
    await tester.drag(find.byType(HomeCollectionCard), const Offset(-240, 0));
    await tester.pumpAndSettle();
    expect(find.text('Only'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  test('Joined membership and test payments never imply completion', () {
    final row = {'collection': collection('Family'), 'expected_amount': 5000};
    expect(joinedPersonalStatus(row), '5,000 FCFA expected');
    // Legacy simulator money is ignored entirely.
    row['contribution_summary'] = {'test_paid_amount': 5000};
    expect(joinedPersonalStatus(row), '5,000 FCFA expected');
    Map<String, dynamic> position(
            String state, int confirmed, int? remaining) =>
        {
          'position': {
            'state': state,
            'membership': 'ACCEPTED',
            'confirmed_amount': confirmed,
            'pending_amount': 0,
            'expected_amount': 5000,
            'remaining_amount': remaining,
          }
        };
    row['contribution_summary'] = position('FULFILLED', 5000, 0);
    expect(joinedPersonalStatus(row), 'Your share is paid');
    row['contribution_summary'] = position('PARTIAL', 2000, 3000);
    expect(joinedPersonalStatus(row), '3,000 FCFA left');
  });

  testWidgets(
    'Request summary excludes resolved requests and counts distinct people',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: RequestSummary(
              onOpen: () {},
              requests: Future.value([
                {
                  'direction': 'SENT',
                  'status': 'PENDING',
                  'amount': 2000,
                  'recipient': {'id': 'a'},
                },
                {
                  'direction': 'SENT',
                  'status': 'PENDING',
                  'amount': 3000,
                  'recipient': {'id': 'a'},
                },
                {
                  'direction': 'SENT',
                  'status': 'DECLINED',
                  'amount': 9000,
                  'recipient': {'id': 'b'},
                },
              ]),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Waiting on 1 person'), findsOneWidget);
      expect(find.text('5,000 FCFA outstanding'), findsOneWidget);
    },
  );

  testWidgets('Empty attention stays hidden and near2pay remains reachable', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: CoordinationHome(
            name: 'Alain',
            avatar: const CircleAvatar(),
            owned: Future.value([]),
            joined: Future.value([]),
            invitations: Future.value([]),
            requests: Future.value([]),
            onRefresh: () async {},
            onCreate: () {},
            onOpenOwned: (_) {},
            onOpenJoined: (_) {},
            onViewJoined: () {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Needs your attention'), findsNothing);
    for (final action in ['New collection', 'Request', 'Send']) {
      expect(find.text(action), findsOneWidget);
    }
    expect(find.text('Recent activity'), findsNothing);
    // Near2Pay stays reachable from Send.
    await tester.tap(find.text('Send'));
    await tester.pumpAndSettle();
    expect(find.text('Pay someone nearby'), findsOneWidget);
  });

  testWidgets(
    'Home limits organized preview and opens the selected joined collection',
    (tester) async {
      Map<String, dynamic>? opened;
      final joined = {
        'collection': collection('Joined group'),
        'expected_amount': 1000,
      };
      await tester.pumpWidget(
        MaterialApp(
          theme: sendohTheme(),
          home: Scaffold(
            body: CoordinationHome(
              name: 'Alain',
              avatar: const CircleAvatar(),
              owned: Future.value([
                collection('First'),
                collection('Second'),
                collection('Third'),
              ]),
              joined: Future.value([joined]),
              onRefresh: () async {},
              onCreate: () {},
              onOpenOwned: (_) {},
              onOpenJoined: (value) => opened = value,
              onViewJoined: () {},
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Third'), findsNothing);
      await tester.tap(find.text('See all 3'));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.text('Third'),
        150,
        scrollable: find.byType(Scrollable).first,
      );
      expect(find.text('Third'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.text('Joined group'),
        150,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.tap(find.text('Joined group'));
      expect(opened?['collection']['name'], 'Joined group');
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'Cards accommodate narrow screens and large text without mixing test totals',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(320, 1000));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      await tester.pumpWidget(
        MaterialApp(
          theme: sendohTheme(),
          home: MediaQuery(
            data: const MediaQueryData(
              size: Size(320, 1000),
              textScaler: TextScaler.linear(2),
            ),
            child: Scaffold(
              body: SingleChildScrollView(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: HomeCollectionCard(
                    data: collection(
                      'A long collection name for our neighbourhood group',
                    ),
                    featured: true,
                    onTap: () {},
                  ),
                ),
              ),
            ),
          ),
        ),
      );
      expect(find.text('2,500 FCFA'), findsOneWidget);
      expect(find.textContaining('Test only:'), findsNothing);
      expect(find.textContaining('Not real funds'), findsNothing);
      expect(find.text('3,000 FCFA'), findsNothing);
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets('Home shows real invitations and opens the matching context', (
    tester,
  ) async {
    Map<String, dynamic>? opened;
    final invitation = {
      'id': 'invite-1',
      'collection': collection('Family invitation'),
    };
    await tester.pumpWidget(
      MaterialApp(
        theme: sendohTheme(),
        home: Scaffold(
          body: CoordinationHome(
            name: 'Alain',
            avatar: const CircleAvatar(),
            owned: Future.value([]),
            joined: Future.value([]),
            invitations: Future.value([invitation]),
            onRefresh: () async {},
            onCreate: () {},
            onOpenOwned: (_) {},
            onOpenJoined: (_) {},
            onViewJoined: () {},
            onReviewInvitation: (value) => opened = value,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Family invitation'),
      100,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(find.text('Family invitation'));
    expect(opened?['id'], 'invite-1');
  });

  testWidgets('Pay entry makes availability explicit and introduces Near2P', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: sendohTheme(),
        home: Scaffold(body: HomeActionBar(onCollect: () {})),
      ),
    );
    await tester.tap(find.text('Send'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Send to a Sendoh user'));
    await tester.pumpAndSettle();
    expect(find.text('Use Near2Pay'), findsOneWidget);
    expect(find.text('Not connected yet'), findsOneWidget);
    await tester.tap(find.byIcon(Icons.arrow_back));
    await tester.pumpAndSettle();
    expect(find.text('Use Near2Pay'), findsNothing);
  });

  testWidgets('Personal payment and group progress remain separate',
      (tester) async {
    await tester.pumpWidget(MaterialApp(
        theme: sendohTheme(),
        home: Scaffold(
            body: HomeJoinedCircle(item: {
          'collection': {
            'name': 'Family',
            'status': 'ACTIVE',
            'target_amount': 10000,
            'collected_amount': 5000
          },
          'expected_amount': 1000,
          'contribution_summary': {
            'position': {
              'state': 'FULFILLED',
              'membership': 'ACCEPTED',
              'confirmed_amount': 1000,
              'pending_amount': 0,
              'expected_amount': 1000,
              'remaining_amount': 0
            }
          },
        }, onTap: () {}))));
    expect(find.text('Your share is paid'), findsOneWidget);
    expect(find.text('Group: 50% collected'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  testWidgets('Joined card opens a group and keeps personal status visible',
      (tester) async {
    bool opened = false;
    await tester.pumpWidget(
      MaterialApp(
        theme: sendohTheme(),
        home: Scaffold(
          body: Align(
            alignment: Alignment.topLeft,
            child: HomeJoinedCircle(
              item: {'collection': collection('Family trip')},
              onTap: () => opened = true,
            ),
          ),
        ),
      ),
    );
    expect(tester.getSize(find.byType(HomeJoinedCircle)).width, 320);
    await tester.tap(find.text('Family trip'));
    expect(opened, isTrue);
    expect(tester.takeException(), isNull);
  });
}
