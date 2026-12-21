"""Tests for the scripts. No network, no whisper and no extra packages needed.

    python3 -m unittest discover tests
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
sys.path.insert(0, SCRIPTS)
import ingest_local  # noqa: E402
import merge_banks  # noqa: E402
import raw_store  # noqa: E402
import transcribe  # noqa: E402
import vtt_tools  # noqa: E402

SRT = """1
00:00:01,000 --> 00:00:04,000
Feed the starter twice a day

2
00:00:04,500 --> 00:00:08,000
Feed the starter twice a day

3
00:00:40,000 --> 00:00:44,000
Then wait until it doubles
"""


def run(script, *args, ok=True, tools=None):
    env = dict(os.environ, PATH=(tools + os.pathsep if tools else '') + os.environ['PATH'])
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args], capture_output=True, text=True, env=env)
    if ok and p.returncode != 0:
        raise AssertionError(p.stdout + p.stderr)
    return p


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def get(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def stub(folder, name, body):
    """A stand-in for a command-line tool."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    put(path, '#!' + sys.executable + '\nimport os, sys\nargs = sys.argv[1:]\n' + body)
    os.chmod(path, 0o755)


class Temp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = os.path.realpath(t.name)

    def path(self, *p):
        return os.path.join(self.dir, *p)


class Captions(unittest.TestCase):
    def test_parse_drops_repeats_and_groups(self):
        cues = vtt_tools.parse_cues(SRT)
        self.assertEqual(len(cues), 2)
        text = vtt_tools.compact_transcript(cues)
        self.assertEqual(text, '[0:01] Feed the starter twice a day\n\n[0:40] Then wait until it doubles\n')

    def test_rolling_captions_are_said_once(self):
        vtt = ('WEBVTT\n\n00:01.000 --> 00:03.000\nfeed the starter\n\n00:03.000 --> 00:05.000\nfeed the starter\n'
               'twice<00:03.500><c> a day</c>\n\n00:05.000 --> 00:07.000\ntwice a day\nand wait\n')
        self.assertEqual(' '.join(t for _, t in vtt_tools.parse_cues(vtt)), 'feed the starter twice a day and wait')

    def test_numbers_notes_and_less_than_survive(self):
        cues = vtt_tools.parse_cues('1\n00:00:01,000 --> 00:00:02,000\n350\n\n2\n00:00:03,000 --> 00:00:04,000\nif x < 5 and y > 2\n')
        self.assertEqual([t for _, t in cues], ['350', 'if x < 5 and y > 2'])
        cues = vtt_tools.parse_cues('WEBVTT\n\nNOTE made by hand\n\n00:01.000 --> 00:02.000\n<i>Hello</i>\n\nNOTE the end\n')
        self.assertEqual([t for _, t in cues], ['Hello'])

    def test_joined_stream_segments(self):
        part = 'WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:900000,LOCAL:00:00:00.000\n\n00:00:0%d.000 --> 00:00:09.000\n%s\n'
        self.assertEqual(vtt_tools.parse_cues(part % (1, 'Feed it') + '\n' + part % (7, 'then wait')), [(1.0, 'Feed it'), (7.0, 'then wait')])

    def test_minus_is_not_a_speaker(self):
        text = vtt_tools.compact_transcript([(1, '-18 degrees'), (2, '- Yes')], speaker_breaks=True)
        self.assertEqual(text, '[0:01] -18 degrees\n\n[0:02] Yes\n')

    def test_slug(self):
        self.assertEqual(vtt_tools.slugify("3. Salt & Water: what's what?"), 'salt-and-water-whats-what')


class Ingest(Temp):
    def setUp(self):
        super().setUp()
        self.src, self.raw = self.path('src'), self.path('kb', 'source', 'raw')
        put(os.path.join(self.src, '2 Shaping.en.srt'), SRT)
        put(os.path.join(self.src, '2 Shaping.md'), 'Homework: shape one loaf.')
        put(os.path.join(self.src, '10 Baking.srt'), SRT)
        put(os.path.join(self.src, 'Extras', 'Rye.txt'), 'Rye needs more water.')

    def lessons(self):
        return json.loads(get(os.path.join(self.raw, 'manifest.json')))['lessons']

    def test_groups_orders_and_writes(self):
        run('ingest_local.py', self.src, '--out', self.raw)
        self.assertEqual([r['slug'] for r in self.lessons()], ['01-2-shaping', '02-10-baking', '03-rye'])
        self.assertEqual(self.lessons()[2]['chapter'], 'Extras')
        d = os.path.join(self.raw, 'lessons', '01-2-shaping')
        self.assertIn('[0:40] Then wait', get(os.path.join(d, 'transcript.md')))
        self.assertIn('Homework', get(os.path.join(d, 'lesson-text.md')))

    def test_numbers_survive_additions(self):
        run('ingest_local.py', self.src, '--out', self.raw)
        put(os.path.join(self.src, '1 Mixing.srt'), SRT)
        run('ingest_local.py', self.src, '--out', self.raw)
        self.assertEqual([r['slug'] for r in self.lessons()], ['01-2-shaping', '02-10-baking', '03-rye', '04-1-mixing'])

    def test_titles(self):
        for stem, title in {'03 Shaping': 'Shaping', '3. Shaping': 'Shaping', '3 - Shaping': 'Shaping', '10 Ways to Fold': '10 Ways to Fold',
                            '2026 Tax Rules': '2026 Tax Rules', '3.5 Percent Salt': '3.5 Percent Salt', 'my-first_loaf': 'My first loaf', '30-Day Challenge': '30-Day Challenge', 'Tip[jNQXAC9IVRw]': 'Tip', '[jNQXAC9IVRw]': 'jNQXAC9IVRw',
                            'Folding [walkthrough]': 'Folding [walkthrough]', '03-20260131-10 Ways [jNQXAC9IVRw]': '10 Ways'}.items():
            self.assertEqual(ingest_local.title_of(stem), title)

    def test_same_video_id_is_the_same_lesson(self):
        put(os.path.join(self.src, '01-20260102-Tips [jNQXAC9IVRw].srt'), SRT)
        run('ingest_local.py', self.src, '--out', self.raw)
        before = [r['slug'] for r in self.lessons()]
        os.rename(os.path.join(self.src, '01-20260102-Tips [jNQXAC9IVRw].srt'), os.path.join(self.src, '07-20260102-Tips [jNQXAC9IVRw].srt'))
        run('ingest_local.py', self.src, '--out', self.raw)
        self.assertEqual([r['slug'] for r in self.lessons()], before)

    def test_a_moved_folder_is_recognised(self):
        run('ingest_local.py', self.src, '--out', self.raw)
        os.rename(self.src, self.path('moved'))
        run('ingest_local.py', self.path('moved'), '--out', self.raw)
        self.assertEqual(len(self.lessons()), 3)

    def test_a_redone_transcript_is_kept(self):
        run('ingest_local.py', self.src, '--out', self.raw)
        t = os.path.join(self.raw, 'lessons', '02-10-baking', 'transcript.md')
        put(t, 'repaired')
        run('ingest_local.py', self.src, '--out', self.raw)
        self.assertEqual(get(t), 'repaired')
        put(os.path.join(self.src, '10 Baking.srt'), SRT.replace('doubles', 'triples'))
        run('ingest_local.py', self.src, '--out', self.raw)
        self.assertIn('triples', get(t))

    def test_unusable_and_empty_files_are_reported(self):
        put(os.path.join(self.src, 'slides.pptx'), 'x')
        put(os.path.join(self.src, 'Empty.srt'), 'nothing here')
        out = run('ingest_local.py', self.src, '--out', self.raw).stdout
        self.assertIn('slides.pptx', out)
        self.assertIn('no captions could be read from Empty.srt', out)

    def test_old_windows_captions_keep_their_accents(self):
        with open(os.path.join(self.src, 'Creme.srt'), 'wb') as f:
            f.write(SRT.replace('starter', 'cr\u00e8me').encode('cp1252'))
        run('ingest_local.py', self.src, '--out', self.raw)
        self.assertIn('cr\u00e8me', get(os.path.join(self.raw, 'lessons', '03-creme', 'transcript.md')))

    def test_other_outputs_of_transcribe_are_not_lessons(self):
        for ext in ('.vtt', '.srt', '.txt', '.transcript.md'):
            put(os.path.join(self.src, 'Talk' + ext), 'WEBVTT\n\n00:01.000 --> 00:02.000\nHi there\n' if ext == '.vtt' else SRT)
        run('ingest_local.py', self.src, '--out', self.raw)
        self.assertEqual([r['slug'] for r in self.lessons()][2:], ['03-talk', '04-rye'])
        d = os.path.join(self.raw, 'lessons', '03-talk')
        self.assertIn('Machine transcript', get(os.path.join(d, 'transcript.md')))
        self.assertFalse(os.path.exists(os.path.join(d, 'lesson-text.md')))

    def test_links_and_youtube_ids(self):
        put(os.path.join(self.src, '11-20260102-Starter tips [jNQXAC9IVRw].srt'), SRT)
        put(self.path('links.tsv'), '2 Shaping\thttps://example.com/2\tShaping a loaf\n')
        run('ingest_local.py', self.src, '--out', self.raw, '--links', self.path('links.tsv'))
        by = {r['title']: r['url'] for r in self.lessons()}
        self.assertEqual([r['createdAt'] for r in self.lessons() if r['title'] == 'Starter tips'], ['2026-01-02'])
        self.assertEqual(by['Shaping a loaf'], 'https://example.com/2')
        self.assertEqual(by['Starter tips'], 'https://www.youtube.com/watch?v=jNQXAC9IVRw')

    def test_index_links_and_search(self):
        run('ingest_local.py', self.src, '--out', self.raw)
        root = self.path('kb')
        for r in self.lessons():
            put(os.path.join(root, 'kb', 'lessons', r['slug'] + '.md'), '# ' + r['title'])
        run('build_index.py', root, '--name', 'Bread', '--date', '1 January 2026')
        run('check_links.py', root)
        out = run('find.py', '--root', root, 'doubles').stdout
        self.assertIn('[0:40]', out)
        self.assertIn('kb/lessons/01-2-shaping.md', out)
        put(os.path.join(root, 'kb', 'A page (old).md'), 'x')
        put(os.path.join(root, 'kb', 'gaps.md'), '[a](<A page (old).md>) [b](A%20page%20(old).md "title")')
        run('check_links.py', root)
        put(os.path.join(root, 'kb', 'gaps.md'), '[gone](lessons/99-nothing.md)')
        self.assertEqual(run('check_links.py', root, ok=False).returncode, 1)

    def test_overlap_is_reported(self):
        long_text = ' '.join(f'word{i}' for i in range(400))
        for n in ('a', 'b'):
            put(os.path.join(self.raw, 'lessons', n, 'transcript.md'), f'# T\n\nSource: x\n\n[0:00] {long_text}\n\n[2:00] end\n')
        out = run('transcript_check.py', self.raw).stdout
        self.assertRegex(out, r'100%\s+lessons/a\s+~\s+lessons/b')


class Recordings(Temp):
    """Reruns of ingest_local.py on real (generated) sound files."""

    def setUp(self):
        super().setUp()
        self.src, self.raw = self.path('src'), self.path('kb', 'source', 'raw')

    def sound(self, name, seconds):
        import wave
        path = os.path.join(self.src, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with wave.open(path, 'wb') as w:  # ffprobe goes by content, so the extension may be anything
            w.setnchannels(1)
            w.setsampwidth(1)
            w.setframerate(1000)
            w.writeframes(bytes([128 + seconds]) * 1000 * seconds)

    def go(self, *args):
        out = run('ingest_local.py', self.src, '--out', self.raw, *args).stdout
        return out, json.loads(get(os.path.join(self.raw, 'manifest.json')))['lessons']

    def test_a_deleted_video_keeps_its_lesson(self):
        self.sound('02 Shaping.wav', 7)
        put(os.path.join(self.src, '02 Shaping.srt'), SRT)
        self.go()
        os.remove(os.path.join(self.src, '02 Shaping.wav'))
        self.sound('03 New.wav', 4)
        _, got = self.go()
        self.assertEqual([(x['slug'], x['durationSeconds']) for x in got], [('01-shaping', 7), ('02-new', 4)])

    def test_inserting_a_file_and_renumbering(self):
        self.sound('Lesson 1.wav', 5)
        self.sound('Lesson 2.wav', 9)
        self.go()
        os.rename(os.path.join(self.src, 'Lesson 2.wav'), os.path.join(self.src, 'Lesson 3.wav'))
        self.sound('Lesson 2.wav', 14)
        _, got = self.go()
        self.assertEqual([(x['slug'], x['durationSeconds'], os.path.basename(x['mediaPath'])) for x in got],
                         [('01-lesson-1', 5, 'Lesson 1.wav'), ('02-lesson-2', 9, 'Lesson 3.wav'), ('03-lesson-2', 14, 'Lesson 2.wav')])

    def test_another_type_with_the_same_name(self):
        self.sound('Talk.wav', 5)
        put(os.path.join(self.src, 'Talk.srt'), SRT)
        self.go()
        self.sound('Talk.aac', 20)
        _, got = self.go()
        self.assertEqual([(x['durationSeconds'], x['hasCaptionTrack']) for x in got], [(5, True), (20, False)])
        self.assertEqual([x['slug'] for x in self.go()[1]], [x['slug'] for x in got])

    def test_captions_that_name_their_file(self):
        self.sound('Talk.wav', 5)
        self.sound('Talk.aac', 20)
        put(os.path.join(self.src, 'Talk.wav.en.srt'), SRT)
        self.assertEqual({x['durationSeconds']: x['hasCaptionTrack'] for x in self.go()[1]}, {5: True, 20: False})

    def test_caption_names_and_empty_captions(self):
        self.sound('Talk.wav', 5)
        put(os.path.join(self.src, 'talk.srt'), 'WEBVTT')
        put(os.path.join(self.src, 'Talk.English.srt'), SRT)
        out, got = self.go()
        self.assertEqual([x['hasCaptionTrack'] for x in got], [True])
        self.assertIn('no captions could be read from talk.srt', out)

    def test_renamed_text_and_replaced_text(self):
        put(os.path.join(self.src, 'Homework.txt'), 'one')
        self.go()
        os.rename(os.path.join(self.src, 'Homework.txt'), os.path.join(self.src, 'Homework week 1.txt'))
        self.assertEqual([x['slug'] for x in self.go()[1]], ['01-homework'])
        put(os.path.join(self.src, 'Homework week 1.txt'), 'two')
        out, got = self.go()
        self.assertEqual(len(got), 1)
        self.assertIn('lesson 01 has new or changed material: Homework week 1.txt', out)

    def test_a_reused_folder_does_not_overwrite(self):
        self.sound('Call.wav', 5)
        put(os.path.join(self.src, 'Call.srt'), SRT)
        self.go()
        os.remove(os.path.join(self.src, 'Call.wav'))
        put(os.path.join(self.src, 'Call.srt'), SRT.replace('doubles', 'triples'))
        self.assertEqual([x['slug'] for x in self.go()[1]], ['01-call', '02-call'])
        self.assertIn('doubles', get(os.path.join(self.raw, 'lessons', '01-call', 'transcript.md')))
        self.assertEqual(len(self.go()[1]), 2)

    def test_leftovers_of_deleted_videos_may_move(self):
        self.sound('A.wav', 5)
        self.sound('B.wav', 9)
        put(os.path.join(self.src, 'A.srt'), SRT)
        put(os.path.join(self.src, 'B.English.srt'), SRT.replace('doubles', 'triples'))
        self.go()
        for f in ('A.wav', 'B.wav'):
            os.remove(os.path.join(self.src, f))
        os.makedirs(os.path.join(self.src, 'Week 1'))
        os.rename(os.path.join(self.src, 'A.srt'), os.path.join(self.src, 'Week 1', 'A.srt'))
        self.assertEqual([(x['slug'], x['durationSeconds']) for x in self.go()[1]], [('01-a', 5), ('02-b', 9)])

    def test_a_renamed_handout_is_not_doubled(self):
        self.sound('02 Shape.wav', 5)
        put(os.path.join(self.src, '02 Shape.pdf'), 'pdf')
        self.go()
        put(os.path.join(self.raw, 'lessons', '01-shape', 'attachments', '02 Shape.extracted.txt'), 'text')
        for e in ('wav', 'pdf'):
            os.rename(os.path.join(self.src, '02 Shape.' + e), os.path.join(self.src, '03 Shape.' + e))
        _, got = self.go()
        self.assertEqual([x['filename'] for x in got[0]['attachments']], ['03 Shape.pdf'])
        self.assertEqual(sorted(os.listdir(os.path.join(self.raw, 'lessons', '01-shape', 'attachments'))), ['03 Shape.extracted.txt', '03 Shape.pdf'])

    def test_course_can_be_corrected_and_late_material_is_announced(self):
        self.sound('A.wav', 5)
        self.go()
        put(os.path.join(self.src, 'A.txt'), 'a late addition')
        out, got = self.go('--course', 'Bread')
        self.assertIn('lesson 01 has new or changed material: A.txt', out)
        self.assertEqual(got[0]['course'], 'Bread')
        self.assertNotIn('material', self.go()[0])

    def test_links_per_subfolder(self):
        for m in ('M1', 'Jane Doe'):
            put(os.path.join(self.src, m, 'Intro.txt'), m)
        put(self.path('l.tsv'), 'M1/Intro\thttps://e.com/1\nJane Doe/Intro\thttps://e.com/2\tCall A\tCalls\n')
        self.go('--links', self.path('l.tsv'))
        _, got = self.go()  # and they stay without the links file
        self.assertEqual({(x['title'], x['chapter'], x['url']) for x in got}, {('Intro', 'M1', 'https://e.com/1'), ('Call A', 'Calls', 'https://e.com/2')})
        put(self.path('l.tsv'), 'Intro\thttps://e.com/1\n')
        self.assertIn('matches 2 files', self.go('--links', self.path('l.tsv'))[0])

    def test_linked_folders_and_lone_transcripts(self):
        put(self.path('other', 'Deep.srt'), SRT)
        put(os.path.join(self.src, 'Solo.transcript.md'), 'x')
        os.symlink(self.path('other'), os.path.join(self.src, 'Module 2'))
        os.symlink(self.src, self.path('other', 'loop'))
        out, got = self.go()
        self.assertEqual([x['slug'] for x in got], ['01-deep'])
        self.assertIn('Solo.transcript.md', out)


class Loom(Temp):
    IDS = ['%032x' % n for n in (1, 2, 3)]

    def setUp(self):
        super().setUp()
        self.tools, self.out = self.path('tools'), self.path('kb', 'source', 'raw', 'recordings')
        stub(self.tools, 'yt-dlp', '''
import json
n = int(args[-1][-32:], 16)
if n == 9: sys.exit("ERROR: private https://signed.example/x?token=SECRET")
if "-J" in args:
    print(json.dumps({"title": "Call %d" % n, "uploader": "Private Person", "upload_date": "2026010%d" % (5 - n), "duration": 60, "url": "https://x/?token=SECRET"}))
else:
    open(args[args.index("-o") + 1].replace("%(ext)s", "wav"), "w").write("wav")
''')
        stub(self.tools, 'whisper-cli', 'open(args[args.index("-of") + 1] + ".vtt", "w").write("WEBVTT\\n\\n00:01.000 --> 00:02.000\\nHello " + args[args.index("-l") + 1] + "\\n")')

    def go(self, *ids, ok=True, args=()):
        put(self.path('ids.txt'), '\n'.join(ids))
        return run('loom_pipeline.py', '--ids', self.path('ids.txt'), '--out', self.out, *args, ok=ok, tools=self.tools)

    def slugs(self):
        return [r['slug'] for r in json.loads(get(os.path.join(self.out, 'manifest.json')))['recordings']]

    def test_numbers_survive_an_earlier_recording(self):
        self.go(self.IDS[0], self.IDS[1], self.IDS[1], args=['--lang', 'es'])
        self.assertEqual(self.slugs(), ['R01-2026-01-03-call-2', 'R02-2026-01-04-call-1'])
        self.assertIn('Hello es', get(os.path.join(self.out, self.slugs()[0], 'transcript.md')))
        self.go(self.IDS[2])
        self.assertEqual(self.slugs(), ['R01-2026-01-03-call-2', 'R02-2026-01-04-call-1', 'R03-2026-01-02-call-3'])

    def test_titles_can_be_replaced_until_transcribed(self):
        self.go(self.IDS[0], args=['--manifest-only'])
        self.go(self.IDS[0] + '\tCall A', args=['--manifest-only'])
        self.assertEqual(self.slugs(), ['R01-2026-01-04-call-a'])

    def test_a_link_taken_out_after_the_listing_is_not_fetched(self):
        self.go(self.IDS[0], self.IDS[1], args=['--manifest-only'])
        self.go(self.IDS[0])
        self.assertEqual(self.slugs(), ['R01-2026-01-04-call-1'])
        self.assertFalse(any('call-2' in f for f in os.listdir(self.out)))

    def test_a_failed_recording_is_not_forgotten(self):
        os.rename(os.path.join(self.tools, 'whisper-cli'), os.path.join(self.tools, 'w'))
        stub(self.tools, 'whisper-cli', 'sys.exit(1)')
        self.assertEqual(self.go(self.IDS[0], ok=False).returncode, 1)
        os.replace(os.path.join(self.tools, 'w'), os.path.join(self.tools, 'whisper-cli'))
        self.go(self.IDS[1])
        self.assertEqual(len(self.slugs()), 2)
        self.assertTrue(all(os.path.exists(os.path.join(self.out, x, 'transcript.md')) for x in self.slugs()))

    def test_unreadable_links_are_reported_and_nothing_signed_is_kept(self):
        p = self.go(self.IDS[0], '%032x' % 9, ok=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn('1 LINKS COULD NOT BE READ', p.stdout)
        self.assertNotIn('SECRET', p.stdout + p.stderr)
        for folder, _, files in os.walk(self.out):
            for f in files:
                self.assertNotIn('SECRET', get(os.path.join(folder, f)))

    def test_a_knowledge_base_of_recordings_only(self):
        self.go(self.IDS[0])
        root = self.path('kb')
        run('transcribe_missing.py', os.path.join(root, 'source', 'raw'))
        put(os.path.join(root, 'kb', 'recordings', self.slugs()[0] + '.md'), 'x')
        run('build_index.py', root, '--name', 'Calls', '--date', 'today')
        run('check_links.py', root)
        index = get(os.path.join(root, 'source', 'INDEX.md'))
        self.assertNotIn('Private Person', index)
        self.assertNotIn('0 lessons', index)


class Skool(Temp):
    def test_numbers_stay_and_titles_may_hold_a_pipe(self):
        tools = self.path('tools')
        stub(tools, 'yt-dlp', 'open(args[args.index("-o") + 1].replace("%(ext)s", "webm" if "b" * 32 in args[-1] else "mp4"), "w").write("v")')
        url = 'https://www.loom.com/share/'

        def go(*lines):
            put(self.path('l'), '\n'.join(lines))
            return run('skool_download.py', '--list', self.path('l'), '--classroom', 'https://www.skool.com/g/classroom/c', '--out', self.path('v'), tools=tools).stdout
        go('intro|Week 1 | Hello|' + url + 'a' * 32, 'shaping|Shaping|' + url + 'b' * 32)
        out = go('intro|Week 1 | Hello|' + url + 'a' * 32, 'wedging|Wedging|' + url + 'c' * 32, 'shaping|Shaping|' + url + 'b' * 32, 'reading|Text only|')
        self.assertEqual(sorted(f for f in os.listdir(self.path('v')) if f[0] != '.'), ['01-intro.mp4', '02-shaping.webm', '03-wedging.mp4'])
        self.assertIn('no video 04-reading', out)
        put(self.path('l'), 'intro|A|\nintro|B|\n')
        self.assertIn('only once', run('skool_download.py', '--list', self.path('l'), '--classroom', 'https://www.skool.com/g/classroom/c', '--out', self.path('v'), ok=False).stderr)


class Transcribe(Temp):
    def setUp(self):
        super().setUp()
        self.tools = self.path('tools')
        stub(self.tools, 'ffmpeg', 'import shutil; shutil.copy(args[args.index("-i") + 1], args[-1])')
        stub(self.tools, 'whisper-cli', """
said = open(args[args.index("-f") + 1]).read(); out = args[args.index("-of") + 1]
open(out + ".vtt", "w").write("WEBVTT\\n\\n00:01.000 --> 00:02.000\\n" + said + "\\n")
open(out + ".srt", "w").write("1\\n00:00:01,000 --> 00:00:02,000\\n" + said + "\\n")
open(out + ".txt", "w").write(said)
""")
        put(self.path('model.bin'), 'x')

    def go(self, *args, ok=True):
        return run('transcribe.py', *args, '--model', self.path('model.bin'), tools=self.tools, ok=ok)

    def said(self, *folder):
        d = self.path(*folder)
        return {f[:-len('.transcript.md')]: get(os.path.join(d, f)).split('] ')[1].strip() for f in os.listdir(d) if f.endswith('.transcript.md')}

    def test_same_names_do_not_share_files(self):
        for week in ('w1', 'w2', 'w3'):
            put(self.path('in', week, 'calls', 'Talk.mp3'), 'about ' + week)
        self.go(self.path('in', 'w2'), '--out', self.path('out'))
        self.go(self.path('in'), '--out', self.path('out'))
        self.assertEqual(self.said('out'), {'Talk': 'about w2', 'Talk-calls': 'about w1', 'Talk-mp3': 'about w3'})

    def test_supplied_captions_and_notes_are_never_replaced(self):
        for name in ('Talk.mp3', 'Other.mp3'):
            put(self.path('in', name), 'whisper')
        put(self.path('in', 'Talk.srt'), 'GOOD')
        put(self.path('in', 'Other.txt'), 'my notes')
        self.go(self.path('in'))
        self.assertEqual((get(self.path('in', 'Talk.srt')), get(self.path('in', 'Other.txt'))), ('GOOD', 'my notes'))
        self.assertEqual(self.said('in'), {'Other': 'whisper'})
        self.go(self.path('in', 'Talk.mp3'), '--force')
        self.assertIn('whisper', get(self.path('in', 'Talk.srt')))

    def test_modules_that_repeat_names(self):
        for m in ('Module 1', 'Module 2', 'Module 10'):
            put(self.path('in', m, '01 Intro.mp3'), 'about ' + m)
        put(self.path('in', 'Module 2', '01 Intro.en.srt'), SRT)
        put(self.path('in', 'Module 1', '02 Water.mp3'), 'about water')
        self.go(self.path('in'), '--out', self.path('d', 'transcripts'))
        os.rename(self.path('in'), self.path('moved'))
        self.go(self.path('moved'), '--out', self.path('d', 'transcripts'))
        run('build_transcripts_doc.py', self.path('d'), '--title', 'T', '--source', 'x', '--no-pdf')
        doc = get(self.path('d', 'T-Transcripts.md'))
        heads = [line[3:] for line in doc.splitlines() if line.startswith('## ') and line[3].isdigit()]
        self.assertEqual(heads, ['1. Module 1: Intro', '2. Module 1: Water', '3. Module 2: Intro', '4. Module 10: Intro'])
        self.assertLess(doc.index('about Module 1'), doc.index('Feed the starter'))
        self.assertNotIn('about Module 2', doc)

    def test_notes_beside_a_transcribed_file_are_kept(self):
        put(self.path('in', 'Talk.mp3'), 'whisper')
        self.go(self.path('in'))
        put(self.path('in', 'Other.mp3'), 'whisper')
        put(self.path('in', 'Other.txt'), 'my own notes')
        self.go(self.path('in'))
        run('ingest_local.py', self.path('in'), '--out', self.path('raw'))
        self.assertIn('my own notes', get(self.path('raw', 'lessons', '01-other', 'lesson-text.md')))
        self.assertFalse(os.path.exists(self.path('raw', 'lessons', '02-talk', 'lesson-text.md')))

    def test_an_empty_folder_is_an_error(self):
        os.makedirs(self.path('in'))
        self.assertEqual(self.go(self.path('in'), ok=False).returncode, 1)

    def test_public_source(self):
        self.assertEqual(transcribe.public_source('https://x.example/v.m3u8?token=1'), 'https://x.example/v.m3u8')
        self.assertEqual(transcribe.public_source('https://www.youtube.com/watch?list=x&v=jNQXAC9IVRw'), 'https://www.youtube.com/watch?v=jNQXAC9IVRw')


class Urls(unittest.TestCase):
    def test_secrets_go_and_the_rest_stays(self):
        self.assertEqual(raw_store.clean_url('https://zoom.example/j/1?pwd=abc&lang=en'), 'https://zoom.example/j/1?lang=en')
        self.assertEqual(raw_store.clean_url('https://www.youtube.com/watch?v=abc'), 'https://www.youtube.com/watch?v=abc')
        self.assertEqual(raw_store.clean_url('mailto:someone@example.com'), '')
        self.assertEqual(raw_store.clean_url('https://[yourdomain].com/x'), '')
        self.assertEqual(raw_store.clean_url('https://e.com/a?X-Goog-Signature=1#access_token=2'), 'https://e.com/a')
        self.assertEqual(raw_store.clean_url('https://e.com/a#policy'), 'https://e.com/a#policy')

    def test_a_replaced_handout_drops_its_old_text(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (('a.pdf', 'old'), ('a.extracted.txt', 'old'), ('new', 'new')):
                put(os.path.join(d, name), text)
            raw_store.replace_handout(os.path.join(d, 'new'), os.path.join(d, 'a.pdf'))
            self.assertEqual(os.listdir(d), ['a.pdf'])


class Whop(Temp):
    META = {'exp': 'exp_1', 'expName': 'Main', 'course': 'c1', 'courseTitle': 'Course', 'chapter': 'One'}

    def bundle(self, **lessons):
        put(self.path('b.json'), json.dumps({'fetchedAt': 'now', 'community': 'demo', 'order': list(lessons),
                                             'lessons': {k: {'meta': self.META, **v} for k, v in lessons.items()}}))
        out = run('whop_extract.py', self.path('b.json'), '--out', self.path('raw')).stdout
        return out, json.loads(get(self.path('raw', 'manifest.json')))['lessons']

    def test_adding_keeps_numbers_and_other_lessons(self):
        put(self.path('src', 'Local.md'), 'text')
        run('ingest_local.py', self.path('src'), '--out', self.path('raw'))
        self.bundle(l1={'title': 'Intro', 'dur': 5}, l3={'title': 'End', 'dur': 5})
        _, got = self.bundle(l1={'title': 'Intro', 'dur': 5}, l2={'title': 'Middle', 'dur': 5}, l3={'title': 'End', 'dur': 5})
        self.assertEqual([r['slug'] for r in got], ['01-local', '02-intro', '03-end', '04-middle'])

    def test_embeds_questions_and_empty_lessons(self):
        out, got = self.bundle(l1={'title': 'Watch', 'embedType': 'youtube', 'embedId': 'jNQXAC9IVRw'},
                               l2={'title': 'Quiz', 'questions': [{'id': 'q', 'question': 'How long?', 'options': [{'id': '1', 'text': 'An hour'}]}]},
                               l3={'title': 'Nothing'})
        self.assertEqual(got[0]['mediaPath'], 'https://www.youtube.com/watch?v=jNQXAC9IVRw')
        self.assertIn('An hour', get(self.path('raw', 'lessons', '02-quiz', 'lesson-text.md')))
        self.assertIn('03-nothing', out)

    def test_bundle_unpacks_without_signed_urls(self):
        doc = {'type': 'doc', 'content': [{'type': 'paragraph', 'content': [{'type': 'text', 'text': 'Hello'}]}]}
        meta = {'exp': 'exp_1', 'expName': 'Main', 'course': 'c1', 'courseTitle': 'Course', 'chapter': 'One'}
        lesson = {'meta': meta, 'title': 'Intro', 'content': json.dumps(doc), 'createdAt': 1767225600, 'dur': 60, 'attachments': [],
                  'vtt': 'WEBVTT\n\n00:01.000 --> 00:02.000\nHi there\n', 'hls': 'https://stream.example/x.m3u8?token=SECRET'}
        put(self.path('b.json'), json.dumps({'fetchedAt': 'now', 'community': 'demo', 'order': ['l1'], 'lessons': {'l1': lesson}}))
        run('whop_extract.py', self.path('b.json'), '--out', self.path('raw'))
        for folder, _, files in os.walk(self.path('raw')):
            for f in files:
                self.assertNotIn('SECRET', get(os.path.join(folder, f)))
        self.assertIn('[0:01] Hi there', get(self.path('raw', 'lessons', '01-intro', 'transcript.md')))


class Merge(Temp):
    def bank(self, sources, kind='rules'):
        for sid, items in sources.items():
            put(self.path('extract', sid, kind + '.json'), json.dumps(items))
        run('merge_banks.py', self.dir)
        return json.loads(get(self.path('banks', kind + '.json')))

    def test_same_rule_merges(self):
        got = self.bank({'s1': [{'rule': 'Rest the dough for 30 minutes before shaping', '_src': ['s1 @1:00']}],
                         's2': [{'rule': 'Rest dough 30 minutes before shaping', '_src': ['s2 @2:00'], 'why': 'it relaxes'}]})
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]['times_seen'], got[0]['_src'], got[0]['why']), (2, ['s1 @1:00', 's2 @2:00'], 'it relaxes'))

    def test_different_numbers_are_kept_as_a_conflict(self):
        got = self.bank({'s1': [{'rule': 'Rest the dough for 30 minutes before shaping'}],
                         's2': [{'rule': 'Rest the dough for 45 minutes before shaping'}]})
        self.assertEqual(len(got), 2)
        self.assertTrue(all(i['conflict'] for i in got))
        self.assertEqual(got[0]['_conflicts_with'], [got[1]['id']])

    def test_not_is_a_conflict(self):
        got = self.bank({'s1': [{'rule': 'Always knead the dough before proofing'}], 's2': [{'rule': 'Never always knead the dough before proofing'}]})
        self.assertEqual([i.get('conflict') for i in got], [True, True])

    def test_always_against_never(self):
        got = self.bank({'s1': [{'rule': 'Always refrigerate the tomatoes'}], 's2': [{'rule': 'Never refrigerate the tomatoes'}]})
        self.assertEqual([i.get('conflict') for i in got], [True, True])

    def test_different_answers_with_different_numbers(self):
        got = self.bank({'s1': [{'question': 'How long to rest dough?', 'answer': '30 minutes'}],
                         's2': [{'question': 'How long to rest dough?', 'answer': '45 minutes'}]}, kind='qa')
        self.assertEqual((len(got), got[0]['conflict'], got[0]['_alternatives']), (1, True, {'answer': ['45 minutes']}))

    def test_an_excluded_twin_does_not_remove_a_good_item(self):
        got = self.bank({'s1': [{'rule': 'Rest the dough for 30 minutes'}], 's2': [{'rule': 'Rest the dough for 30 minutes', 'exclude': True, 'reason': 'pitch'}]})
        self.assertEqual(len(got), 1)

    def test_excluded_items_are_logged(self):
        self.assertEqual(self.bank({'s1': [{'rule': 'Something private', 'exclude': True, 'reason': 'names a member'}]}), [])
        self.assertIn('names a member', get(self.path('banks', 'exclusions.jsonl')))

    def test_non_english_text_has_tokens(self):
        self.assertTrue(merge_banks.tokens('Замесить тесто'))


class Receiver(Temp):
    def test_only_the_given_origin_may_post(self):
        import socket
        import time
        import urllib.error
        import urllib.request
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([sys.executable, os.path.join(SCRIPTS, 'recv.py'), self.dir, '--origin', 'https://ok.example', '--port', str(port)],
                             stdout=subprocess.DEVNULL)
        try:
            def post(origin, name):
                req = urllib.request.Request(f'http://127.0.0.1:{port}/{name}', data=b'x', headers={'Origin': origin})
                return urllib.request.urlopen(req, timeout=5).status
            for _ in range(50):
                try:
                    self.assertEqual(post('https://ok.example', 'good.txt'), 200)
                    break
                except urllib.error.URLError:
                    time.sleep(0.1)
            with self.assertRaises(urllib.error.HTTPError):
                post('https://evil.example', 'bad.txt')
        finally:
            p.kill()
            p.wait()
        self.assertEqual(os.listdir(self.dir), ['good.txt'])


if __name__ == '__main__':
    unittest.main()
