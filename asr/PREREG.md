# Can a local recogniser replace OpenAI as the gate for Longwave's sung words? (written 2027-01-01, before any local run)
Lines: 120 drawn at random (seed 1) from worded phrases in voice_cache that carry an OpenAI verdict; leads re-sung by the same engine.
Rule today: words go on air if WER against the written line <= 0.5.
Measured for each local model:
1. Decoy test (ground truth = what was written): score each recording against 20 other lines of the same set. A false pass = WER <= 0.5 on a wrong line.
2. Vocalise control: 30 of the same melodies sung on one syllable, scored against their written line. Pass must be ~0.
3. Agreement with OpenAI's verdict, and OpenAI's own numbers on the same decoys.
Accept a model if: false passes on decoys <= 1%, vocalise passes <= 1 of 30, agreement with OpenAI >= 80%, and under 30 s per line on 4 threads.
Not measured: whether a person understands the line. Both recognisers are stand-ins for that.

Note before results: output capped at 40 tokens (a held 'ah' came back as a 440-letter scream, 70 s).
Candidate added before any scoring: NVIDIA Parakeet TDT 0.6B (v2 English, v3 multilingual), int8 ONNX; its cost grows with clip length, Whisper's is a fixed 30 s window.
Found before full scoring, from a 20-line repeat: the live gate never tells OpenAI the language; "And here, the sun." came back as "Und hier der Sohn."
New arm: OpenAI with language=en on all 120 lines and 30 vocalises. Adopt if decoy false passes stay <= 1% and vocalise passes <= 1 of 30. A higher pass rate alone is not proof: telling a recogniser the language can also coerce noise into English, which is what the two controls watch.

## Second stage (written after looking at 66 of 120 Parakeet v2 lines, before any fresh line)
Parakeet v2 at the live cut-off (WER <= 0.5) FAILS the first rule: agreement 60%, wrong-line passes 2.3%. At WER <= 0.34 it looked good (wrong-line 0.15%), but that cut-off was chosen on these data.
Fresh test: 60 worded phrases not in the first 120. Each is sung as written; if the local gate refuses, up to two other lines with the same syllable count are sung on the same notes.
Accept for air if, on the fresh recordings: wrong-line passes <= 0.5%; and OpenAI (language=en), which takes no part in the choice, hears the accepted lines at WER <= 0.5 clearly more often than all lines as written (34 of 120 = 28%).
Yield to report: share of phrases that keep words, against 32% today.

## Result (2027-01-01)
Stage 1: Parakeet v2 at WER <= 0.5 rejected (agreement 62%, wrong-line passes 2.0%, vocalise 0 of 30). OpenAI with language=en: 34 of 120, no better than without (37). small.en, large-v3-turbo and Parakeet v3 stopped early and are not judged; turbo needed about 35 s a line on 3 busy cores.
Stage 2: wrong-line passes 5 of 2,600 = 0.19% (met). OpenAI hears accepted lines 14 of 36 = 39%, refused 29 of 94 = 31%, as written 20 of 60 = 33% (NOT met). Not adopted.
Next: a person writes down ten lines (ears.py); the key is not published until then.
