import copy
import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from iptv.core import Entry, identify, parse_m3u, sort_key, validate_catalog
from iptv.epg import merge_guides, parse_xml, timestamp
from iptv.pipeline import (build, collect, load_config, playlist, prepare,
                           selection, validate_public, write_json)
from iptv.rights import allowed, grant_allows, select_authorized

NOW = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
SOURCE = 'https://example.org/playlist.mpd'
STREAM = 'https://example.org/rai1.mpd'
LOGO = 'https://example.org/rai1.png'


def grant(kind, resource, channels=None):
    return {'status': 'approved', 'scope': kind, 'resources': [resource],
            'channels': channels or ['Rai1.it'], 'rights_holder': 'Synthetic fixture owner',
            'reviewer': 'Test fixture', 'basis': 'Synthetic permission for test data only',
            'evidence_url': 'https://example.org/permission', 'territory': 'worldwide',
            'reviewed_on': '2026-12-01', 'valid_until': '2026-12-31'}


def policy():
    return {'version': 1, 'source': grant('playlist-derivative', SOURCE),
            'streams': [grant('stream-link-publication', STREAM)], 'logos': [], 'epg': []}


def source_text():
    return '#EXTM3U\n#EXTINF:-1 tvg-id="Rai1.it" tvg-logo="' + LOGO + '",Rai 1 HD\n' + STREAM + '\n'


def guide(cid='Rai1.it@HD', start='20261207120000 +0000', stop='20261207130000 +0000'):
    return (f'<tv><channel id="{cid}"><display-name>Fixture</display-name></channel>'
            f'<programme channel="{cid}" start="{start}" stop="{stop}">'
            '<title lang="it">Programma di prova &amp; test</title><desc lang="it">Test</desc>'
            '<icon src="https://example.org/unauthorized-art.jpg"/></programme></tv>').encode()


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.settings, self.catalog, self.default_rights = load_config('config')
        self.settings = {**self.settings, 'source_url': SOURCE}
        self.rai = {**self.catalog[0], 'url': STREAM, 'logo': ''}
        self.policy = policy()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name) / 'work'
        self.output = Path(self.tmp.name) / 'public'

    def prepared(self):
        with patch('iptv.pipeline.download', return_value=source_text().encode()):
            return prepare(self.settings, self.catalog, self.policy, self.work, NOW)

    def test_repository_defaults_are_withheld_offline(self):
        with patch('iptv.pipeline.download', side_effect=AssertionError('No network')):
            self.assertEqual(prepare(self.settings, self.catalog, self.default_rights, self.work, NOW), [])
            s = build(self.settings, self.catalog, self.default_rights, self.work, self.output, NOW)
        self.assertEqual((s['state'], s['channels'], s['programmes']), ('withheld', 0, 0))
        self.assertEqual(len(parse_xml((self.output / 'epg.xml.gz').read_bytes())), 0)
        self.assertNotIn('viamotion', ''.join(p.read_text(errors='ignore') for p in self.output.iterdir()))

    def test_m3u_bom_comments_and_comma_in_attribute(self):
        raw = '\ufeff#EXTM3U\r\n#EXTREM #EXTINF:-1,Ignored\n#EXTREM https://example.org/ignored\n'
        raw += '#EXTINF:-1 group-title="a,b" tvg-id="Rai1.it",Rai 1 HD\n#EXTVLCOPT:foo=bar\n' + STREAM
        self.assertEqual(parse_m3u(raw), [Entry('Rai 1 HD', 'Rai1.it', '', STREAM)])

    def test_m3u_rejects_broken_inputs(self):
        for raw in ('<MPD/>', '#EXTM3U\n'+STREAM, '#EXTM3U\n#EXTINF:-1,Rai 1',
                    '#EXTM3U\n#EXTINF:-1,Rai 1\n#EXTINF:-1,Rai 2\n'+STREAM,
                    '#EXTM3U\n#EXTINF:-1 tvg-id="bad,broken'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_m3u(raw)

    def test_upstream_orphan_url_is_not_attached_to_previous_channel(self):
        issues = []
        entries = parse_m3u(source_text() + 'https://example.org/orphan\n', ignore_orphans=True, issues=issues)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].url, STREAM)
        self.assertEqual(issues, [{'reason': 'orphan_url_ignored', 'line': 4}])

    def test_invalid_url_protocols_and_credentials_are_excluded(self):
        for url in ('http://example.org/tv', 'file:///etc/passwd', 'javascript:alert(1)',
                    'https://user:secret@example.org/live', 'https://example.org/a b'):
            with self.subTest(url=url):
                self.assertEqual(parse_m3u('#EXTM3U\n#EXTINF:-1,Rai 1\n'+url), [])

    def test_conflicting_identity_is_quarantined(self):
        matches, issues = identify([Entry('Rai Sport HD', 'raiscuola.it', '', STREAM)], self.catalog)
        self.assertEqual(matches, [])
        self.assertEqual(issues, [{'channel': 'RaiScuola.it', 'reason': 'identity_conflict'}])

    def test_aliases_case_and_unknown_channels(self):
        entries = [Entry('Rai Sport HD', 'Raisport1.it', '', STREAM),
                   Entry('LA7 CINEMA HD 720p', 'la7cinema.it', '', STREAM),
                   Entry('Italiana HD', 'raiscuola.it', '', STREAM),
                   Entry('Not a catalog channel', '', '', STREAM)]
        pairs, issues = identify(entries, self.catalog)
        self.assertEqual([c['id'] for c, _ in pairs], ['LA7d.it', 'RaiScuola.it', 'RaiSport.it'])
        self.assertEqual(issues, [])
        scuola = pairs[1][0]
        self.assertEqual((scuola['name'], scuola['lcn'], scuola['epg']['xmltv_id']),
                         ('Rai Scuola', 57, 'RaiScuola.it@SD'))

    def test_known_name_does_not_override_unknown_id(self):
        self.assertEqual(identify([Entry('Rai 1', 'Unknown.it', '', STREAM)], self.catalog)[0], [])

    def test_duplicates_prefer_best_authorized_variant(self):
        entries = [Entry('Rai 1 FHD', 'Rai1.it', '', 'https://example.org/unapproved'),
                   Entry('Rai 1 SD', 'Rai1.it', '', STREAM), Entry('Rai 1 HD', 'Rai1.it', '', STREAM)]
        pairs, _ = identify(entries, self.catalog)
        selected, _ = select_authorized(pairs, self.policy, NOW.date())
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]['url'], STREAM)

    def test_lcn_and_rsi_order_without_invented_lcn(self):
        ordered = sorted(self.catalog[::-1], key=sort_key)
        self.assertEqual([c['lcn'] for c in ordered[:9]], list(range(1, 10)))
        self.assertEqual([c['id'] for c in ordered[9:11]], ['RSILa1.ch', 'RSILa2.ch'])
        rsi = [{**c, 'url': STREAM, 'logo': ''} for c in ordered[9:11]]
        self.assertNotIn('tvg-chno', playlist(rsi, self.settings['site_url']).decode())

    def test_invalid_catalog_rejected(self):
        for key, value in [('id', self.catalog[1]['id']), ('lcn', 2), ('category', 'bad\n#EXTINF')]:
            catalog = copy.deepcopy(self.catalog)
            catalog[0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_catalog(catalog)

    def test_grant_requires_exact_scope_channel_resource_and_worldwide(self):
        g = grant('stream-link-publication', STREAM)
        self.assertTrue(grant_allows(g, 'stream-link-publication', STREAM, 'Rai1.it', NOW.date()))
        for key, value in [('status', 'pending'), ('territory', 'CH'), ('scope', 'private-use'),
                           ('channels', ['Rai2.it']), ('resources', ['https://example.org']),
                           ('evidence_url', ''), ('rights_holder', ''), ('reviewer', ''), ('basis', ''),
                           ('valid_until', '2026-12-06'), ('reviewed_on', '2026-12-08')]:
            with self.subTest(key=key):
                self.assertFalse(grant_allows({**g, key: value}, 'stream-link-publication', STREAM, 'Rai1.it', NOW.date()))

    def test_grant_lists_cannot_be_substring_matches(self):
        g = grant('stream-link-publication', STREAM)
        for key, value in [('resources', STREAM+'?different'), ('channels', 'Rai1.itOther')]:
            self.assertFalse(grant_allows({**g, key: value}, g['scope'], STREAM, 'Rai1.it', NOW.date()))

    def test_expiry_at_day_boundary(self):
        g = grant('stream-link-publication', STREAM)
        self.assertTrue(grant_allows(g, g['scope'], STREAM, 'Rai1.it', date(2026, 12, 31)))
        self.assertFalse(grant_allows(g, g['scope'], STREAM, 'Rai1.it', date(2027, 1, 1)))

    def test_source_grant_is_required_even_with_stream_grant(self):
        self.policy['source']['status'] = 'pending'
        selected, issues = selection(self.settings, self.catalog, self.policy, self.work, NOW)
        self.assertEqual(selected, [])
        self.assertEqual(issues[0]['reason'], 'source_rights_missing')

    def test_logo_approval_is_independent(self):
        self.prepared()
        selected, _ = selection(self.settings, self.catalog, self.policy, self.work, NOW)
        self.assertEqual(selected[0]['logo'], '')
        self.policy['logos'] = [grant('logo-link-publication', LOGO)]
        self.assertEqual(selection(self.settings, self.catalog, self.policy, self.work, NOW)[0][0]['logo'], LOGO)

    def test_cached_source_tampering_or_age_rejected(self):
        self.prepared()
        with self.assertRaises(ValueError):
            selection(self.settings, self.catalog, self.policy, self.work, NOW + timedelta(hours=14))
        (self.work / 'source.m3u').write_text(source_text()+'\n')
        with self.assertRaises(ValueError):
            selection(self.settings, self.catalog, self.policy, self.work, NOW)

    def test_empty_live_source_fails(self):
        with patch('iptv.pipeline.download', return_value=b'#EXTM3U\n'), self.assertRaises(ValueError):
            prepare(self.settings, self.catalog, self.policy, self.work, NOW)

    def test_epg_not_read_without_its_own_grant(self):
        data, count = merge_guides({'guidatv.sky.it': b'bad xml'}, [self.rai], self.policy, NOW)
        self.assertEqual(count, 0)
        self.assertEqual(parse_xml(data).find('channel').get('id'), 'Rai1.it')

    def authorize_epg(self, cid='Rai1.it', site='guidatv.sky.it'):
        self.policy['epg'].append(grant('xmltv-redistribution', site, [cid]))

    def test_epg_maps_ids_and_removes_unapproved_images(self):
        self.authorize_epg()
        data, count = merge_guides({'guidatv.sky.it': guide()}, [self.rai], self.policy, NOW)
        root = parse_xml(data)
        self.assertEqual(count, 1)
        self.assertEqual(root.find('programme').get('channel'), 'Rai1.it')
        self.assertEqual(root.find('programme/title').text, 'Programma di prova & test')
        self.assertIsNone(root.find('programme/icon'))

    def test_epg_merges_italian_and_swiss_sources(self):
        self.authorize_epg()
        self.authorize_epg('RSILa1.ch', 'tv.blue.ch')
        rsi = {**next(c for c in self.catalog if c['id']=='RSILa1.ch'), 'logo': '', 'url': STREAM}
        data, count = merge_guides({'guidatv.sky.it': guide(), 'tv.blue.ch': guide('RSILa1.ch@SD')},
                                  [self.rai, rsi], self.policy, NOW)
        self.assertEqual(count, 2)
        self.assertEqual({n.get('channel') for n in parse_xml(data).findall('programme')}, {'Rai1.it', 'RSILa1.ch'})

    def test_epg_deduplicates_and_ignores_other_channels(self):
        self.authorize_epg()
        root = parse_xml(guide())
        root.append(copy.deepcopy(root.find('programme')))
        root.append(parse_xml(guide('Unapproved.it')).find('programme'))
        import xml.etree.ElementTree as ET
        _, count = merge_guides({'guidatv.sky.it': ET.tostring(root)}, [self.rai], self.policy, NOW)
        self.assertEqual(count, 1)

    def test_epg_missing_stale_or_wrong_source_fails(self):
        self.authorize_epg()
        for guides in ({}, {'tv.blue.ch': guide()}, {'guidatv.sky.it': b'<tv/>'},
                       {'guidatv.sky.it': guide(stop='20261207110000 +0000')},
                       {'guidatv.sky.it': guide(start='20261205120000 +0000', stop='20261205130000 +0000')}):
            with self.subTest(guides=guides), self.assertRaises(ValueError):
                merge_guides(guides, [self.rai], self.policy, NOW)

    def test_timezone_is_required_and_dst_offsets_supported(self):
        self.assertEqual(timestamp('20261025023000 +0200').utcoffset(), timedelta(hours=2))
        self.assertEqual(timestamp('20261025023000 +0100').utcoffset(), timedelta(hours=1))
        with self.assertRaises(ValueError):
            timestamp('20261207120000')

    def test_xml_entities_dtd_utf16_and_decompression_limit(self):
        for raw in (b'<!DOCTYPE tv [<!ENTITY a "hello">]><tv>&a;</tv>', '<tv/>'.encode('utf-16')):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_xml(raw)
        with patch('iptv.epg.MAX_XML', 64), self.assertRaises(ValueError):
            parse_xml(gzip.compress(b'<tv>'+b' '*200+b'</tv>'))

    def test_standard_xmltv_doctype_is_removed_without_loading_it(self):
        self.assertEqual(parse_xml(b'<?xml version="1.0"?><!DOCTYPE tv SYSTEM "xmltv.dtd"><tv/>').tag, 'tv')
        with self.assertRaises(ValueError):
            parse_xml(b'<!DOCTYPE tv SYSTEM "https://example.org/external.dtd"><tv/>')

    def test_full_authorized_build_and_reproducible_gzip(self):
        self.prepared()
        self.authorize_epg()
        (self.work / 'guidatv.sky.it.xml').write_bytes(guide())
        status = build(self.settings, self.catalog, self.policy, self.work, self.output, NOW)
        first = (self.output / 'epg.xml.gz').read_bytes()
        build(self.settings, self.catalog, self.policy, self.work, self.output, NOW)
        self.assertEqual(first, (self.output / 'epg.xml.gz').read_bytes())
        self.assertEqual((status['state'], status['channels'], status['programmes']), ('ready', 1, 1))
        self.assertNotIn(LOGO, (self.output / 'playlist.m3u').read_text())

    def test_revocation_removes_content_instead_of_reusing_cache(self):
        self.prepared()
        build(self.settings, self.catalog, self.policy, self.work, self.output, NOW)
        self.policy['streams'] = []
        status = build(self.settings, self.catalog, self.policy, self.work, self.output, NOW)
        self.assertEqual(status['channels'], 0)
        self.assertNotIn(STREAM, (self.output / 'playlist.m3u').read_text())

    def test_output_cannot_contain_private_inputs(self):
        self.output.mkdir()
        (self.output / 'source.m3u').write_text(source_text())
        with self.assertRaises(ValueError):
            build(self.settings, self.catalog, self.default_rights, self.work, self.output, NOW)

    def test_output_symlink_rejected(self):
        self.output.symlink_to(Path(self.tmp.name), target_is_directory=True)
        with self.assertRaises(ValueError):
            build(self.settings, self.catalog, self.default_rights, self.work, self.output, NOW)

    def test_published_artifact_tampering_detected(self):
        build(self.settings, self.catalog, self.default_rights, self.work, self.output, NOW)
        (self.output / 'playlist.m3u').write_text(source_text())
        with self.assertRaises(ValueError):
            validate_public(self.output, self.settings, self.catalog, self.default_rights, NOW)

    def test_old_publication_is_detected_by_url_verifier(self):
        build(self.settings, self.catalog, self.default_rights, self.work, self.output, NOW)
        with self.assertRaises(ValueError):
            validate_public(self.output, self.settings, self.catalog, self.default_rights, NOW + timedelta(hours=27))

    def test_collect_does_not_run_external_commands_without_rights(self):
        with patch('iptv.pipeline.subprocess.run', side_effect=AssertionError('No scraper')):
            self.assertEqual(collect(self.settings, self.catalog, self.default_rights, self.work, '.epg', NOW), 0)

    def test_collect_checks_pin_and_only_passes_approved_channel(self):
        self.prepared()
        self.authorize_epg()
        upstream = Path(self.tmp.name) / 'epg'
        site_dir = upstream / 'sites' / 'guidatv.sky.it'
        site_dir.mkdir(parents=True)
        (site_dir / 'guidatv.sky.it.channels.xml').write_text('<channels><channel site="guidatv.sky.it" site_id="DTH#899" xmltv_id="Rai1.it@HD" lang="it">Rai 1</channel></channels>')
        def run(cmd, **kwargs):
            self.assertIn('--channels', cmd)
            root = parse_xml(Path(cmd[cmd.index('--channels')+1]).read_bytes())
            self.assertEqual(len(root), 1)
            self.assertEqual(root[0].get('xmltv_id'), 'Rai1.it@HD')
            Path(cmd[cmd.index('--output')+1]).write_bytes(guide())
        with patch('iptv.pipeline.subprocess.check_output', return_value=self.settings['epg_revision']), patch('iptv.pipeline.subprocess.run', side_effect=run):
            self.assertEqual(collect(self.settings, self.catalog, self.policy, self.work, upstream, NOW), 1)
        with patch('iptv.pipeline.subprocess.check_output', return_value='wrong'), self.assertRaises(ValueError):
            collect(self.settings, self.catalog, self.policy, self.work, upstream, NOW)

    def test_workflow_uses_same_epg_revision_as_config(self):
        workflow = Path('.github/workflows/update.yml').read_text()
        self.assertIn('ref: '+self.settings['epg_revision'], workflow)


if __name__ == '__main__':
    unittest.main()
