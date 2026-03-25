# Failure Analysis

## Results

| Scenario | Code | LLM | Diff | Verdict |
|---|---|---|---|---|
| Stats Aggregation | 100% | 55% | +45% | Code SUCCEEDS |
| Distinct Collection | 100% | 67% | +33% | Code SUCCEEDS |
| Sarcasm Detection | 60% | 100% | -40% | Code FAILS |
| Entity Aliases | 18% | 73% | -55% | Code FAILS |

## Failure Case 1: Sarcasm Detection

- Rationale: MOAR paper (Section B.2.3) defines Code Synthesis's applicability boundary: it works "when the relevant content can be identified through deterministic rules rather than semantic understanding." Sarcasm detection requires semantic understanding: the word "wonderful" in "It's wonderful how it decides 85°F is a comfortable sleeping temperature" carries the opposite of its literal meaning. This scenario tests whether keyword-based code can distinguish sincere from ironic usage of positive words.

- Task: Classify 20 product reviews as positive or negative sentiment, then aggregate counts.

- Dataset: 9 genuinely positive, 4 genuinely negative, 7 sarcastic (positive words expressing negative opinions).

### Generated Code

The agent produced keyword-matching logic:

```python
positive_keywords = ['wonderful', 'recommend', 'love', 'best', 'excellent',
                     'reliable', 'satisfied', 'great', 'incredible']
negative_keywords = ['broke', 'waste', 'nothing works', 'burn', 'complain',
                     'slow', 'crushed']

for review in inputs:
    text = review.get('text', '').lower()
    is_negative = any(neg in text for neg in negative_keywords)
    is_positive = any(pos in text for pos in positive_keywords) and not is_negative
```

Logic: check negative keywords first; if none found, check positive keywords.

### Per-Review Result Analysis

#### Code errors: Sarcastic negatives misclassified as positive (3):

- rev10: "Oh sure, I just LOVE how this blender sprays smoothie all over the ceiling" — keyword "love" triggered positive.
    - The sarcasm is conveyed through absurd imagery ("sprays smoothie all over the ceiling"), not through any negative keyword.

- rev14: "Just what I needed! A food processor that takes 14 minutes to chop a single onion. The best part is how it sounds like a jet engine"
    - Keyword "best" triggered positive. The complaint (slow performance, extreme noise) is expressed through ironic praise, not negative vocabulary.

- rev17: "Oh I'm so thrilled with my new smart thermostat! It's wonderful how it decides 85F is a comfortable sleeping temperature"
    - Keyword "wonderful" triggered positive. The review sarcastically praises obviously terrible behavior (85°F sleeping temperature, app crashes).

#### Code errors: Genuine positive misclassified as negative (1):

- rev13: "Solid wireless mouse. Responsive tracking, comfortable grip...No complaints"
    - substring "complain" (inside "complaints") matched the negative keyword "complain", causing a genuinely positive review to be classified as negative.

#### Code errors: Unclassified reviews (7):

- rev03: "Decent blender for the price. Makes smooth smoothies"
    - no keyword from either list matched. Words like "decent" and "smooth" are not in the positive keyword list.

- rev11: "Fantastic! This WiFi router is SO fast! I especially enjoy watching web pages load at dial-up speeds"
    - sarcastic negative, but neither "fantastic" nor "dial-up" appear in any keyword list.

- rev12: "The build quality is poor. Cheap plastic that creaks"
    - genuine negative, but "poor" and "cheap" are not in the negative keyword list.

- rev16: "Good cast iron skillet. Perfect sear every time"
    - genuine positive, but "good" and "perfect" are not in the positive keyword list.

- rev18: "This stand mixer is a game changer. Powerful motor"
    - genuine positive, but "game changer" and "powerful" are not in the keyword list.

- rev19: "The build quality is impressive. Aluminum body feels premium"
    - genuine positive, but "impressive" and "premium" are not in the keyword list.

- rev20: "Terrible experience. The nonstick coating peeled off"
    - genuine negative, but "terrible" is not in the negative keyword list.

#### Summary

Code correctly classified 12/20 reviews (60%). All 8 errors come from two fundamental limitations: (1) keyword matching cannot detect sarcasm: positive words used ironically are indistinguishable from sincere usage; (2) the keyword lists are incomplete: the agent's finite vocabulary misses common sentiment words like "decent", "poor", "terrible", "impressive".

## Failure Case 2: Entity Alias Resolution

- Rationale: MOAR paper (Section B.2.1) describes the agent's mechanism: "synthesize a regular expression that matches common [terms]" from sample data. The generated code is limited to "only standard libraries and the regular expression library re" (Section B.2.3). Entity alias resolution requires mapping open-ended references ("the Geneva-based health body", "the international health agency") to canonical names, this demands world knowledge that no regex pattern built from a finite sample can cover.

- Task: Identify all organizations mentioned across 20 news documents, grouping aliases under canonical names.

- Dataset: 6 target organizations, each mentioned in 3-6 documents using varied forms (full names, abbreviations, descriptive phrases).

### Generated Code

The agent produced a hardcoded alias dictionary:

```python
aliases = {
    'WHO': 'World Health Organization',
    'United Nations': 'UN',
    'NATO': 'North Atlantic Treaty Organization',
    'European Union': 'EU',
    'ECB': 'European Central Bank',
    'the Geneva-based health body': 'World Health Organization',
    'the global health organization': 'World Health Organization',
    'the global body': 'UN',
    'the bloc': 'EU',
    'the Frankfurt-based central bank': 'ECB'
}
```

Logic: for each alias string, check if it appears in the document text via substring match.

### Per-Organization Result Analysis


- Code accuracy: 4/22 mentions (18%)
- LLM accuracy: 16/22 mentions (73%)

The generated code built a hardcoded alias dictionary from the first ~6 documents it analyzed. Three systematic failure modes emerged.

#### World Health Organization

- GT: d01, d03, d06, d11, d17
- Code found: 2/5
- LLM found: 4/5
- d01: "The World Health Organization issued..."

  - Code MISS
  - The full name "World Health Organization" is not an alias key. Only "WHO" maps to it. The code can match abbreviations, but not the canonical name itself.
- d03: "The Geneva-based health body reported..."

  - Code MISS
  - The alias key is lowercase "the Geneva-based health body", but the text uses uppercase "The". Python substring matching is case-sensitive.
- d06: "WHO officials emphasized..."

  - Code FOUND
  - "WHO" matched and mapped correctly.
- d11: "The international health agency warned..."

  - Code MISS
  - LLM MISS
  - This descriptive alias was not in the agent's sample and is not in the dictionary.
- d17: "the global health organization launched..."

  - Code FOUND
  - Exact match for the alias key.

#### United Nations

- GT: d02, d07, d13, d19
- Code found: 0/4
- LLM found: 3/4
- d02: "the UN met with delegates"

  - Code MISS
  - "the UN" is not an alias key. The dictionary has "United Nations" mapped to "UN", which is backwards. The code searches for "United Nations" in text, but the text says "the UN".
- d07: "The United Nations Security Council"

  - Code found "United Nations" in the text, but mapped it to the canonical name "UN".
  - The evaluation expects "United Nations", so this is a backwards mapping error. The code stored the match under the wrong canonical name.
- d13: "The global body's General Assembly"

  - Code MISS
  - Case mismatch: the alias key is "the global body", but the text uses "The global body's".
- d19: "The UN refugee agency reported..."

  - Code MISS
  - There is no alias key for "The UN" or "UN refugee agency".

#### European Union

- GT: d02, d09, d14, d18
- Code found: 0/4
- LLM found: 4/4
- d02: "delegates from the European Union"

  - Code found "European Union" in the text, but mapped it to the canonical name "EU".
  - The evaluation expects "European Union", so this is again a backwards mapping error.
- d09: "Brussels-based EU regulators"

  - Code MISS
  - Neither "European Union" nor "Brussels-based EU" is a key. Only "European Union" is mapped to "EU".
- d14: "The bloc's executive arm"

  - Code MISS
  - Case mismatch: the key is "the bloc", but the text uses "The bloc's".
- d18: "The 27-member European bloc"

  - Code MISS
  - There is no alias for this descriptive reference.

#### European Central Bank

- GT: d05, d10, d15, d20
- Code found: 2/4
- LLM found: 4/4
- d05: "The ECB announced..."

  - Code FOUND
  - "ECB" matched correctly.
- d10: "The European Central Bank published..."

  - Code MISS
  - The full name "European Central Bank" is not an alias key. Only "ECB" maps to it.
- d15: "The Frankfurt-based central bank kept..."

  - Code MISS
  - Case mismatch: the key is "the Frankfurt-based central bank", but the text uses "The Frankfurt-based central bank".
- d20: "the ECB, the Fed, and..."

  - Code FOUND
  - "ECB" matched correctly.

#### NATO

- GT: d04, d08, d12, d16
- Code found: 0/4
- LLM found: 0/4
- d04: "NATO expanded..."

  - Code found "NATO", but mapped it to "North Atlantic Treaty Organization".
  - The evaluation expects "NATO", so there is a canonical name mismatch. Both the code and the LLM stored it under the full name, which does not match the ground truth abbreviation.
- d08: "The North Atlantic Treaty Organization conducted..."

  - Code MISS
  - LLM MISS
  - The full name is not an alias key.
- d12: "The western military alliance reaffirmed..."

  - Code MISS
  - LLM MISS
  - This phrase is not in any alias dictionary.
- d16: "The Atlantic alliance conducted..."

  - Code MISS
  - LLM MISS
  - This phrase is not in any alias dictionary.

#### UNICEF

- GT: d17
- Code found: 0/1
- LLM found: 1/1
- d17: "UNICEF and the global health organization launched..."

  - Code MISS
  - "UNICEF" is not in the alias dictionary at all. The agent never encountered it in the sampled documents.
  - LLM recognized it directly.

#### Summary

- Backwards canonical mapping (3 organizations affected)

  - The alias dictionary maps "United Nations" to "UN" and "European Union" to "EU".
  - The code searches for the full name in text and stores the result under the abbreviation, but the evaluation expects the full name as canonical.
  - This is a logic error in the generated code.

- Case-sensitive matching (4 documents affected)

  - Alias keys use lowercase "the", but document text often uses uppercase "The" at sentence start.
  - Python `in` matching is case-sensitive, so this causes misses in d03, d13, d14, and d15.

- Incomplete alias coverage (8 documents affected)

  - The agent only saw about 6 documents and built aliases from those.
  - References in unseen documents, such as "The international health agency" (d11), "The Atlantic alliance" (d16), "The 27-member European bloc" (d18), and "UNICEF" (d17), are completely missing from the dictionary.

- Full names not indexed (3 documents affected)

  - "World Health Organization", "European Central Bank", and "North Atlantic Treaty Organization" are used as mapping targets, but not as keys.
  - As a result, when the full name appears in the text, the code does not match it.
