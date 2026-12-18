import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sendoh_organizer/core/api.dart';
import 'package:sendoh_organizer/features/collections/invitations.dart';

class MembersApi extends SendohApi {
  MembersApi({this.private = false}) : super('https://example.invalid', 'session');
  final bool private;
  @override
  Future<dynamic> request(String path,
      {Map<String, dynamic>? body, String? key, bool retry = true}) async {
    expect(path, '/me/joined-collections/c1/members');
    if (private) throw ApiException(403, 'The organizer keeps this list private.');
    return {
      'collection': 'Kribi trip',
      'members': [
        {'name': 'Brenda Ngo', 'status': 'PAID', 'you': false},
        {'name': 'Alain Mbarga', 'status': 'NOT_YET', 'you': true},
        {'name': 'Paul Tchana', 'status': 'CONFIRMING', 'you': false},
      ],
    };
  }
}

Widget host(SendohApi api) => MaterialApp(
    home: Scaffold(
        body: ListView(children: [WhoHasPaid(api: api, collectionId: 'c1')])));

void main() {
  testWidgets('Members see names and status, never amounts', (tester) async {
    await tester.pumpWidget(host(MembersApi()));
    await tester.pumpAndSettle();
    expect(find.text('Who has paid'), findsOneWidget);
    expect(find.text('1 of 3'), findsOneWidget);
    expect(find.text('Alain Mbarga (you)'), findsOneWidget);
    expect(find.text('Paid'), findsOneWidget);
    expect(find.text('Not yet'), findsOneWidget);
    expect(find.text('Confirming'), findsOneWidget);
    expect(find.textContaining('FCFA'), findsNothing);
  });

  testWidgets('A private list shows nothing at all', (tester) async {
    await tester.pumpWidget(host(MembersApi(private: true)));
    await tester.pumpAndSettle();
    expect(find.text('Who has paid'), findsNothing);
  });
}
