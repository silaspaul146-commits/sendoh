import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sendoh_organizer/design/design.dart';

void main() {
  testWidgets('Going home stops at the tabs, never the sign-in screen',
      (tester) async {
    final nav = GlobalKey<NavigatorState>();
    await tester.pumpWidget(MaterialApp(
        navigatorKey: nav, home: const Scaffold(body: Text('Sign in'))));
    nav.currentState!.push(MaterialPageRoute<void>(
        settings: const RouteSettings(name: homeRouteName),
        builder: (_) => const Scaffold(body: Text('Home tabs'))));
    await tester.pumpAndSettle();
    nav.currentState!.push(MaterialPageRoute<void>(
        builder: (_) => const Scaffold(body: Text('Payment'))));
    await tester.pumpAndSettle();
    final before = homeTabRequests.value;

    finishToHome(tester.element(find.text('Payment')),
        icon: Icons.check, title: 'Request sent', body: 'Ama will see it.');
    await tester.pumpAndSettle();

    expect(find.text('Home tabs'), findsOneWidget);
    expect(find.text('Payment'), findsNothing);
    expect(find.text('Request sent'), findsOneWidget); // the popup, over Home
    expect(homeTabRequests.value, before + 1); // and the Home tab is shown
    await tester.tap(find.text('Got it'));
    await tester.pumpAndSettle();
    expect(find.text('Home tabs'), findsOneWidget);
  });
}
