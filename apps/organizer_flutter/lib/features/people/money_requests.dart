import 'package:sendoh_organizer/core/i18n.dart';
import 'dart:convert';
import 'dart:math';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:sendoh_organizer/core/api.dart';
import 'package:sendoh_organizer/design/design.dart';
import 'package:sendoh_organizer/features/people/people_flows.dart';
import 'package:sendoh_organizer/features/people/person_payments.dart';

/// The request's state from the reader's side. "Received" only after delivery.
String requestHeadline(Map<String, dynamic> r) {
  final mine = r['direction'] == 'RECEIVED'; // I was asked to pay
  final requester = '${r['requester']['name']}';
  final payer = '${r['recipient']['name']}';
  final amount = personMoney(r['amount']);
  switch (r['status']) {
    case 'PAID':
      return mine
          ? t('Paid · delivered to {requester}', {'requester': requester})
          : t('Paid · you received {amount}', {'amount': amount});
    case 'PAYMENT_REVIEW':
      return t('Payment needs attention · nobody pays again');
    case 'DECLINED':
      return mine
          ? t('You declined this request')
          : t('{payer} declined', {'payer': payer});
    case 'CANCELLED':
      return mine
          ? t('{requester} cancelled this request', {'requester': requester})
          : t('You cancelled this request');
    case 'EXPIRED':
      return t('This request expired');
    case 'PROCESSING':
      return r['payment_phase'] == 'DELIVERING'
          ? (mine
              ? t('You paid · delivering to {requester}',
                  {'requester': requester})
              : t('{payer} paid · on its way to you', {'payer': payer}))
          : (mine
              ? t('Confirming your payment')
              : t('{payer} is paying', {'payer': payer}));
  }
  return mine
      ? t('{requester} is waiting for your payment', {'requester': requester})
      : t('Waiting for {payer}', {'payer': payer});
}

String requestStatus(dynamic value) =>
    {
      'PENDING': t('Awaiting payment'),
      'PROCESSING': t('Payment in progress'),
      'PAYMENT_REVIEW': t('Payment under review'),
      'PAID': t('Paid'),
      'DECLINED': t('Declined'),
      'CANCELLED': t('Cancelled'),
      'EXPIRED': t('Expired'),
    }[value] ??
    t('Checking status');

class ApiPeopleGateway implements PeopleFlowGateway {
  ApiPeopleGateway(this.api, this.userId);
  final SendohApi api;
  final String userId;
  @override
  Future<ResolvedPerson> resolve(String identity,
      {required bool fromQr}) async {
    final p = await api.request('/people/resolve',
        body: {'identity': identity, 'from_qr': fromQr});
    return ResolvedPerson(
        id: p['id'],
        name: p['name'],
        identity: p['identity'],
        receivingReady: p['receiving_ready'] != false);
  }

  @override
  Future<void> remindReceiving(String personId) => api
      .request('/people/receiving-reminder', body: {'recipient_id': personId});

  @override
  Future<String?> scan(BuildContext context) async {
    await showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
                title: Text(t('QR scanning is not connected yet')),
                content: Text(
                    t('Use the person’s Sendoh username to pay or request.')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c), child: Text(t('Done')))
                ]));
    return null;
  }

  @override
  Future<void> openCheckout(BuildContext context, PeopleDraft draft) async {
    if (draft.intent == PeopleIntent.pay) {
      await Navigator.push(
          context,
          MaterialPageRoute<void>(
              builder: (_) => PersonCheckout(
                  api: api,
                  target: {
                    'recipient_id': draft.person.id,
                    'amount': draft.amount
                  },
                  method: draft.method == 'Orange Money' ? 'ORANGE' : 'MTN')));
      return;
    }
    final body = <String, dynamic>{
      'recipient_id': draft.person.id,
      'amount': draft.amount,
      'reason': draft.note,
      'expires_at': draft.expiry == null
          ? null
          : DateTime(draft.expiry!.year, draft.expiry!.month, draft.expiry!.day,
                      23, 59, 59)
                  .millisecondsSinceEpoch ~/
              1000
    };
    await Navigator.push(
        context,
        MaterialPageRoute<void>(
            builder: (_) => RequestSend(
                api: api,
                userId: userId,
                body: body,
                personName: draft.person.name)));
  }
}

class RequestSend extends StatefulWidget {
  const RequestSend(
      {super.key,
      required this.api,
      required this.userId,
      this.body,
      this.personName});
  final SendohApi api;
  final String userId;
  final Map<String, dynamic>? body;
  final String? personName;
  @override
  State<RequestSend> createState() => _RequestSendState();
}

class _RequestSendState extends State<RequestSend> {
  static const storage = FlutterSecureStorage();
  Map<String, dynamic>? envelope, result;
  String? error;
  bool busy = true;

  /// The requester must say where they receive money, or the payer hits a dead end.
  bool? receivingReady;
  String get storageKey => 'sendoh-request-pending-${widget.userId}';

  Future<void> checkReceiving() async {
    try {
      final r = await widget.api.request('/me/receiving-destination');
      final d = r['destination'];
      if (mounted) {
        setState(
            () => receivingReady = d is Map && d['identity_current'] == true);
      }
    } catch (_) {
      if (mounted) {
        setState(() => receivingReady = false);
      }
    }
  }

  Future<void> setUpReceiving() async {
    await Navigator.of(context).push(MaterialPageRoute<void>(
        builder: (_) => ReceivingDetails(api: widget.api)));
    await checkReceiving();
  }

  @override
  void initState() {
    super.initState();
    restore();
    checkReceiving();
  }

  Future<void> restore() async {
    try {
      final saved = await storage.read(key: storageKey);
      if (!mounted) {
        return;
      }
      if (saved != null) {
        envelope = Map<String, dynamic>.from(jsonDecode(saved));
      } else if (widget.body != null) {
        final random = Random.secure();
        envelope = {
          'key': List.generate(24,
                  (_) => random.nextInt(256).toRadixString(16).padLeft(2, '0'))
              .join(),
          'body': widget.body,
          'name': widget.personName
        };
      }
    } catch (_) {
      error = t('Couldn’t restore the request. Please try again.');
    }
    if (mounted) {
      setState(() => busy = false);
    }
  }

  Future<void> send() async {
    if (busy || envelope == null) {
      return;
    }
    setState(() {
      busy = true;
      error = null;
    });
    try {
      // Persist both payload and key BEFORE submitting. A retry sends exactly these.
      await storage.write(key: storageKey, value: jsonEncode(envelope));
      final data = await widget.api.request('/money-requests',
          body: Map<String, dynamic>.from(envelope!['body']),
          key: envelope!['key']);
      if (mounted) {
        setState(() => result = Map<String, dynamic>.from(data));
      }
      await storage.delete(key: storageKey);
    } catch (e) {
      if (e is ApiException && [403, 404, 422, 429].contains(e.status)) {
        await storage.delete(key: storageKey);
        if (mounted) {
          setState(() => error = t(
              'Request was not sent. Go back to correct the details or try later. {e}',
              {'e': e}));
        }
        return;
      }
      if (mounted) {
        setState(() => error = result == null
            ? t('The result could not be confirmed. Retry this saved request; do not create another. {e}',
                {'e': e})
            : t('Request saved. Local cleanup needs a retry; reopening will check the same request.'));
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final name = '${envelope?['name'] ?? t('this person')}';
    final reviewing = envelope != null && result == null;
    return Scaffold(
        appBar: AppBar(
            title: Text(
                result == null ? t('Review and send') : t('Request sent'))),
        bottomNavigationBar: reviewing
            ? _actions([
                FilledButton(
                    onPressed: busy || receivingReady != true ? null : send,
                    child: Text(t('Send request'))),
              ])
            : result != null
                ? _actions([
                    FilledButton(
                        onPressed: () => Navigator.pushReplacement(
                            context,
                            MaterialPageRoute<void>(
                                builder: (_) => MoneyRequestDetail(
                                    api: widget.api, id: result!['id']))),
                        child: Text(t('View request'))),
                  ])
                : null,
        body: Column(children: [
          if (busy) const LinearProgressIndicator(),
          Expanded(
              child: _centered([
            if (reviewing) ...[
              _RequestHero(
                  name: name,
                  line: t('You’re asking them for'),
                  amount: personMoney(envelope!['body']['amount']),
                  reason: envelope!['body']['reason']?.toString()),
              const SizedBox(height: 24),
              SurfaceCard(
                  child: Column(children: [
                SummaryRow(
                    t('Expires'),
                    envelope!['body']['expires_at'] == null
                        ? t('No expiry')
                        : expiryDate(envelope!['body']['expires_at'])),
                SummaryRow(t('Cost to send'), t('Free')),
              ])),
              const SizedBox(height: 14),
              Text(
                  t('{name} sees it and chooses whether to pay. Nobody is charged by a request.',
                      {'name': name}),
                  textAlign: TextAlign.center,
                  style: SendohTextStyles.caption),
              if (receivingReady == false) ...[
                const SizedBox(height: 16),
                SurfaceCard(
                    color: SendohColors.amberSoft,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(t('Choose where you receive money first'),
                              style:
                                  const TextStyle(fontWeight: FontWeight.w600)),
                          const SizedBox(height: 6),
                          Text(t(
                              'Then the person you ask can pay you straight away.')),
                          TextButton(
                              onPressed: setUpReceiving,
                              child: Text(t('Set receiving details'))),
                        ])),
              ],
            ],
            if (!busy && envelope == null)
              Text(t('No saved request to resume.'),
                  textAlign: TextAlign.center),
            if (result != null) ...[
              const Center(
                  child: CircleAvatar(
                      radius: 40,
                      backgroundColor: SendohColors.tealSoft,
                      child: Icon(Icons.check,
                          size: 44, color: SendohColors.teal))),
              const SizedBox(height: 18),
              Text(t('Request sent'),
                  textAlign: TextAlign.center,
                  style: SendohTextStyles.headingMedium),
              const SizedBox(height: 8),
              Text(t('We’ll let you know when they pay or decline.'),
                  textAlign: TextAlign.center, style: SendohTextStyles.caption),
            ],
            if (error != null)
              Padding(
                  padding: const EdgeInsets.only(top: 16),
                  child: Text(error!,
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: SendohColors.red))),
          ])),
        ]));
  }
}

class MoneyRequestInbox extends StatefulWidget {
  const MoneyRequestInbox({super.key, required this.api, required this.userId});
  final SendohApi api;
  final String userId;
  @override
  State<MoneyRequestInbox> createState() => _MoneyRequestInboxState();
}

class _MoneyRequestInboxState extends State<MoneyRequestInbox> {
  late Future<dynamic> data;
  @override
  void initState() {
    super.initState();
    load();
  }

  void load() {
    data = widget.api.request('/money-requests');
  }

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(title: Text(t('Money requests')), actions: [
        IconButton(
            tooltip: t('Refresh'),
            onPressed: () => setState(load),
            icon: const Icon(Icons.refresh))
      ]),
      body: ListView(padding: const EdgeInsets.all(20), children: [
        TextButton(
            onPressed: () async {
              await Navigator.push(
                  context,
                  MaterialPageRoute<void>(
                      builder: (_) =>
                          RequestSend(api: widget.api, userId: widget.userId)));
              if (mounted) {
                setState(load);
              }
            },
            child: Text(t('Resume an interrupted request'))),
        FutureBuilder<dynamic>(
            future: data,
            builder: (context, snapshot) {
              if (snapshot.hasError) {
                return Text(
                    t('Requests could not load. Use Refresh to try again.'));
              }
              if (!snapshot.hasData) {
                return const LinearProgressIndicator();
              }
              final rows = snapshot.data['items'] as List;
              if (rows.isEmpty) {
                return Text(t('No money requests yet.'));
              }
              return Column(children: [
                Text(t('Latest 100 requests · sent and received')),
                ...rows.map((r) => ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(
                        '${r['amount']} FCFA · ${r['direction'] == 'SENT' ? r['recipient']['name'] : r['requester']['name']}'),
                    subtitle: Text(
                        '${r['reason']} · ${requestHeadline(Map<String, dynamic>.from(r))}'),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () async {
                      await Navigator.push(
                          context,
                          MaterialPageRoute<void>(
                              builder: (_) => MoneyRequestDetail(
                                  api: widget.api, id: r['id'])));
                      if (mounted) {
                        setState(load);
                      }
                    })),
              ]);
            }),
      ]));
}

class MoneyRequestDetail extends StatefulWidget {
  const MoneyRequestDetail({super.key, required this.api, required this.id});
  final SendohApi api;
  final String id;
  @override
  State<MoneyRequestDetail> createState() => _MoneyRequestDetailState();
}

class _MoneyRequestDetailState extends State<MoneyRequestDetail> {
  Map<String, dynamic>? data;
  String? error;
  bool busy = false;
  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final r = await widget.api.request('/money-requests/${widget.id}');
      if (mounted) {
        final first = data == null;
        setState(() => data = Map<String, dynamic>.from(r));
        if (first && data!['status'] == 'PENDING') {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
              content: Row(children: [
            const Icon(Icons.schedule, color: SendohColors.tealSoft, size: 20),
            const SizedBox(width: 12),
            Expanded(child: Text(requestHeadline(data!))),
          ])));
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() => error = '$e');
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
      }
    }
  }

  Future<void> respond() async {
    final action = data!['direction'] == 'SENT' ? 'CANCEL' : 'DECLINE';
    final yes = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
                title: Text(action == 'CANCEL'
                    ? t('Cancel request?')
                    : t('Decline request?')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c, false),
                      child: Text(t('Keep request'))),
                  TextButton(
                      onPressed: () => Navigator.pop(c, true),
                      child: Text(t('Confirm')))
                ]));
    if (!mounted || yes != true) {
      return;
    }
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final r = await widget.api.request('/money-requests/${widget.id}/respond',
          body: {'action': action});
      if (mounted) {
        setState(() => data = Map<String, dynamic>.from(r));
      }
    } catch (e) {
      if (mounted) {
        setState(() => error = '$e');
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = data;
    final received = d?['direction'] == 'RECEIVED';
    final pending = d?['status'] == 'PENDING';
    final other = d == null
        ? ''
        : '${received ? d['requester']['name'] : d['recipient']['name']}';
    return Scaffold(
        appBar: AppBar(title: Text(t('Money request')), actions: [
          IconButton(
              tooltip: t('Refresh'),
              onPressed: busy ? null : load,
              icon: const Icon(Icons.refresh))
        ]),
        bottomNavigationBar: d == null
            ? null
            : pending
                ? _actions([
                    if (received)
                      FilledButton(
                          onPressed: busy ? null : pay,
                          child: Text(t('Review payment'))),
                    const SizedBox(height: 4),
                    TextButton(
                        onPressed: busy ? null : respond,
                        child: Text(received
                            ? t('Decline request')
                            : t('Cancel request'))),
                  ])
                : d['payment_order_id'] != null
                    ? _actions([
                        OutlinedButton(
                            onPressed: openPayment,
                            child: Text(d['status'] == 'PAID'
                                ? t('View receipt')
                                : t('View payment'))),
                      ])
                    : null,
        body: Column(children: [
          if (busy) const LinearProgressIndicator(),
          Expanded(
              child: _centered([
            if (d != null) ...[
              _RequestHero(
                  name: other,
                  line: received ? t('asked you for') : t('You asked them for'),
                  amount: personMoney(d['amount']),
                  reason: d['reason']?.toString()),
              // Waiting is said once, in a popup; final states stay on screen.
              if (!pending) ...[
                const SizedBox(height: 18),
                Center(
                    child: Semantics(
                        liveRegion: true,
                        child: StatusBadge(requestHeadline(d),
                            pending: d['status'] != 'PAID'))),
              ],
              const SizedBox(height: 24),
              SurfaceCard(
                  child: Column(children: [
                SummaryRow(
                    t('Expires'),
                    d['expires_at'] == null
                        ? t('No expiry')
                        : expiryDate(d['expires_at'])),
              ])),
              if (received && pending) ...[
                const SizedBox(height: 14),
                Text(t('You’ll see the fees before you approve.'),
                    textAlign: TextAlign.center,
                    style: SendohTextStyles.caption),
              ],
            ],
            if (error != null)
              Padding(
                  padding: const EdgeInsets.only(top: 16),
                  child: Text(error!,
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: SendohColors.red))),
          ])),
        ]));
  }

  Future<void> pay() async {
    await Navigator.push(
        context,
        MaterialPageRoute<void>(
            builder: (_) => PersonCheckout(
                api: widget.api, target: {'request_id': widget.id})));
    if (mounted) load();
  }

  Future<void> openPayment() async {
    await Navigator.push(
        context,
        MaterialPageRoute<void>(
            builder: (_) => PersonCheckout(
                api: widget.api, orderId: data!['payment_order_id'])));
    if (mounted) load();
  }
}

/// "25 Dec 2026" from the server's Unix seconds.
String expiryDate(dynamic seconds) => displayDate(
    DateTime.fromMillisecondsSinceEpoch((seconds as num).toInt() * 1000)
        .toIso8601String());

/// The centered top of a request: who, how much, what for.
class _RequestHero extends StatelessWidget {
  const _RequestHero(
      {required this.name,
      required this.line,
      required this.amount,
      this.reason});
  final String name, line, amount;
  final String? reason;
  @override
  Widget build(BuildContext context) => Column(children: [
        PersonAvatar(name, radius: 36),
        const SizedBox(height: 14),
        Text(name,
            textAlign: TextAlign.center, style: SendohTextStyles.titleSmall),
        const SizedBox(height: 2),
        Text(line,
            textAlign: TextAlign.center, style: SendohTextStyles.caption),
        const SizedBox(height: 18),
        FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(amount, style: SendohTextStyles.displayLarge)),
        if (reason != null && reason!.isNotEmpty) ...[
          const SizedBox(height: 12),
          Container(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7),
              decoration: BoxDecoration(
                  color: SendohColors.tealSoft,
                  borderRadius: BorderRadius.circular(20)),
              child: Text(reason!,
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                      color: SendohColors.teal,
                      fontSize: 13,
                      fontWeight: FontWeight.w600))),
        ],
      ]);
}

/// Content centered in the space above the pinned actions; scrolls if tall.
Widget _centered(List<Widget> children) => LayoutBuilder(
    builder: (context, box) => SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(24, 16, 24, 16),
        child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: box.maxHeight - 32),
            child: Center(
                child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 480),
                    child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: children))))));

/// Buttons held at the bottom, above the system bar.
Widget _actions(List<Widget> buttons) => SafeArea(
    minimum: const EdgeInsets.fromLTRB(24, 8, 24, 16),
    child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: buttons));
