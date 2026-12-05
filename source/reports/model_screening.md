# Model screening (E01/E02-style), training bills only, 2026-12-06
Command: scratch model_bench.py (single full-image call per model, prompt full_image_v1, schema canon-v3). Labels: data/train/labels/level1_labels.json. Our scoring methodology, not official.
```

=== openai:gpt-5.5  {'bills': 5, 'field_accuracy': 0.9778, 'fields_correct': 88, 'fields_total': 90, 'line_item_precision': 1.0, 'line_item_recall': 1.0, 'missing': 0, 'hallucinated': 0}  history=56/62  max_ms=46948
   IESCO_0004 missing [] halluc []
      tariff: pred='A-1a(01)' gold='A-1A(01)'
   LESCO_0005 missing [] halluc []
      tariff: pred='A-1b(03)' gold='A-1b(03)T'

=== openai:gpt-6.2-sol  {'bills': 5, 'field_accuracy': 1.0, 'fields_correct': 90, 'fields_total': 90, 'line_item_precision': 1.0, 'line_item_recall': 1.0, 'missing': 0, 'hallucinated': 0}  history=60/62  max_ms=43941

=== openai:gpt-5.4  {'bills': 5, 'field_accuracy': 0.9889, 'fields_correct': 89, 'fields_total': 90, 'line_item_precision': 1.0, 'line_item_recall': 1.0, 'missing': 0, 'hallucinated': 0}  history=58/62  max_ms=85629
   LESCO_0006 missing [] halluc []
      sanctioned_load_kw: pred=14 gold=1

=== gemini:gemini-3.5-flash  {'bills': 5, 'field_accuracy': 1.0, 'fields_correct': 90, 'fields_total': 90, 'line_item_precision': 1.0, 'line_item_recall': 1.0, 'missing': 0, 'hallucinated': 0}  history=62/62  max_ms=240314

=== gemini:gemini-4-hydrogen  {'bills': 5, 'field_accuracy': 1.0, 'fields_correct': 90, 'fields_total': 90, 'line_item_precision': 1.0, 'line_item_recall': 1.0, 'missing': 0, 'hallucinated': 0}  history=62/62  max_ms=197324

[exited with code 0]
```
