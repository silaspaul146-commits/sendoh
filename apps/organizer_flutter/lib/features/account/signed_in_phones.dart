import 'package:flutter/material.dart';

import 'package:sendoh_organizer/core/api.dart';
import 'package:sendoh_organizer/core/i18n.dart';
import 'package:sendoh_organizer/design/design.dart';
import 'package:sendoh_organizer/design/settings_ui.dart' show SettingsSection;
import 'package:sendoh_organizer/features/home/home.dart' show timeAgo;

/// The phones this account is signed in on. A phone you don't know can be
/// signed out from here: it can no longer open the account or get its
/// notifications.
class SignedInPhonesScreen extends StatefulWidget {
  const SignedInPhonesScreen({super.key, required this.api});
  final SendohApi api;
  @override
  State<SignedInPhonesScreen> createState() => _SignedInPhonesScreenState();
}

class _SignedInPhonesScreenState extends State<SignedInPhonesScreen> {
  List<Map<String, dynamic>>? phones;
  String? error;
  bool busy = false;

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    try {
      final data = await widget.api.request('/me/devices');
      if (!mounted) return;
      setState(() {
        error = null;
        phones = [
          for (final d in (data['devices'] as List? ?? const []))
            Map<String, dynamic>.from(d as Map)
        ];
      });
    } catch (e) {
      if (mounted) setState(() => error = t('Could not load your phones.'));
    }
  }

  Future<bool> ask(String title, String body, String action) async =>
      await showDialog<bool>(
          context: context,
          builder: (d) => AlertDialog(
                title: Text(title),
                content: Text(body),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(d, false),
                      child: Text(t('Cancel'))),
                  TextButton(
                      onPressed: () => Navigator.pop(d, true),
                      child: Text(action)),
                ],
              )) ==
      true;

  Future<void> signOut(Map<String, dynamic>? phone) async {
    final ok = phone == null
        ? await ask(
            t('Sign out of all other phones?'),
            t(
                'Only this phone stays signed in. The others will need a new code to open Sendoh.'),
            t('Sign out all'))
        : await ask(
            t('Sign out {name}?', {'name': phone['name']}),
            t('That phone will need a new code to open Sendoh.'),
            t('Sign out'));
    if (!ok || !mounted) return;
    final messenger = ScaffoldMessenger.of(context);
    setState(() => busy = true);
    try {
      await widget.api.request(
          phone == null
              ? '/me/devices/sign-out-others'
              : '/me/devices/${phone['id']}/sign-out',
          body: {});
      messenger.showSnackBar(SnackBar(content: Text(t('Signed out.'))));
    } on ApiException catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(t(e.message))));
    } finally {
      if (mounted) setState(() => busy = false);
      await load();
    }
  }

  String detail(Map<String, dynamic> p) {
    if (p['current'] == true) return t('This phone');
    final seen = p['last_active_at'] as num?;
    return seen == null
        ? t('Signed in')
        : t('Active {when}', {'when': timeAgo(seen.toInt(), DateTime.now())});
  }

  @override
  Widget build(BuildContext context) {
    final list = phones;
    final others = list?.where((p) => p['current'] != true).length ?? 0;
    return Scaffold(
        appBar: AppBar(title: Text(t('Signed-in phones')), actions: [
          InfoButton(t('Signed-in phones'),
              t('These phones can open your Sendoh account. If you see one you don’t know, sign it out, then contact Sendoh. Sendoh never asks for your code.')),
          const SizedBox(width: 8),
        ]),
        body: RefreshIndicator(
            onRefresh: load,
            child: ListView(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                children: [
                  if (error != null)
                    Padding(
                        padding: const EdgeInsets.symmetric(vertical: 24),
                        child: Text(error!,
                            textAlign: TextAlign.center,
                            style: SendohTextStyles.bodyMedium)),
                  if (list == null && error == null)
                    const Padding(
                        padding: EdgeInsets.all(40),
                        child: Center(child: CircularProgressIndicator())),
                  if (list != null)
                    SettingsSection(children: [
                      for (final p in list)
                        _PhoneRow(
                            phone: p,
                            detail: detail(p),
                            onSignOut: busy ? null : () => signOut(p)),
                    ]),
                  if (others > 0) ...[
                    const SizedBox(height: 24),
                    OutlinedButton(
                        onPressed: busy ? null : () => signOut(null),
                        child: Text(t('Sign out of all other phones'))),
                  ],
                ])));
  }
}

class _PhoneRow extends StatelessWidget {
  const _PhoneRow(
      {required this.phone, required this.detail, required this.onSignOut});
  final Map<String, dynamic> phone;
  final String detail;
  final VoidCallback? onSignOut;
  @override
  Widget build(BuildContext context) {
    final current = phone['current'] == true;
    return Padding(
        padding: const EdgeInsets.fromLTRB(16, 12, 8, 12),
        child: Row(children: [
          Container(
              width: 42,
              height: 42,
              decoration: BoxDecoration(
                  color: SendohColors.tealSoft,
                  borderRadius: BorderRadius.circular(12)),
              child: Icon(
                  phone['platform'] == 'ios'
                      ? Icons.phone_iphone
                      : Icons.phone_android,
                  color: SendohColors.ink,
                  size: 22)),
          const SizedBox(width: 14),
          Expanded(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                Text(phone['name'] as String? ?? t('Phone'),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        fontSize: 16, fontWeight: FontWeight.w500)),
                const SizedBox(height: 2),
                Text(detail,
                    style: TextStyle(
                        fontSize: 14,
                        color: current
                            ? SendohColors.teal
                            : SendohColors.secondary)),
              ])),
          if (!current)
            TextButton(onPressed: onSignOut, child: Text(t('Sign out'))),
        ]));
  }
}
