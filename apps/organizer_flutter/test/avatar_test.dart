import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sendoh_organizer/design/design.dart';

Widget _host(Widget child) =>
    MaterialApp(home: Scaffold(body: Center(child: child)));

void main() {
  test('initials use first and last name, ignore symbols and numbers', () {
    expect(initialsOf('Nadia Mbarga'), 'NM');
    expect(initialsOf('  christelle  '), 'C');
    expect(initialsOf('Ange Bertrand Fouda'), 'AF');
    expect(initialsOf('@sendoh_demo'), 'S');
    expect(initialsOf('+237 600 000 001'), '');
    expect(initialsOf(''), '');
    expect(initialsOf(null), '');
    expect(initialsOf('élodie ngo'), 'ÉN');
  });

  test('the same name always gets the same tint', () {
    expect(avatarTint('Nadia Mbarga'), avatarTint('nadia mbarga '));
  });

  testWidgets('no photo shows initials', (tester) async {
    await tester.pumpWidget(_host(const PersonAvatar('Brenda Tchoumi')));
    expect(find.text('BT'), findsOneWidget);
  });

  testWidgets('no usable name shows a person outline, never "?"',
      (tester) async {
    await tester.pumpWidget(_host(const PersonAvatar('+237600000001')));
    expect(find.byIcon(Icons.person_outline), findsOneWidget);
    expect(find.text('?'), findsNothing);
  });

  testWidgets('a damaged photo falls back to initials without an error',
      (tester) async {
    await tester.pumpWidget(
        _host(const PersonAvatar('Ange Fouda', photo: 'not base64 at all!')));
    await tester.pump();
    expect(tester.takeException(), isNull);
    expect(find.text('AF'), findsOneWidget);
  });

  testWidgets('member maps without a name or photo still render',
      (tester) async {
    await tester.pumpWidget(_host(const MemberAvatar({'avatar': ''})));
    expect(tester.takeException(), isNull);
    expect(find.byIcon(Icons.person_outline), findsOneWidget);
  });

  testWidgets('large accessibility text does not overflow the circle',
      (tester) async {
    await tester.pumpWidget(MediaQuery(
        data: const MediaQueryData(textScaler: TextScaler.linear(2)),
        child: _host(const PersonAvatar('Mireille Ngono', radius: 15))));
    expect(tester.takeException(), isNull);
    expect(tester.getSize(find.byType(PersonAvatar)), const Size(30, 30));
  });
}
