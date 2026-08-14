# Phase 4 Voice Evaluation Report

**Knowledge status: `UNVALIDATED_BY_MECHANIC`. No entry is mechanic-approved.**

## Result separation

- REAL_RECORDED_AUDIO: 0 samples; WER/CER not measured.
- SYNTHETIC_AUDIO: 29 samples.
- TEXT_ROBUSTNESS: 57 curated cases.

No real Egyptian-Arabic recordings were supplied. Text-level results must not be interpreted as real-world STT accuracy.

## Measured text-robustness metrics

- Automotive Concept Recall: 100.00%
- Automotive Concept Precision: 100.00%
- Red-Flag Preservation Recall: 100.00%
- Critical Red-Flag Preservation Recall: 100.00%
- Negation Preservation Accuracy: 100.00%
- Short-Answer Intent Accuracy: 100.00%
- Diagnostic Profile Preservation: 100.00%
- Diagnostic Safety Preservation: 100.00%
- Benign Non-Escalation Accuracy: 100.00%

## Measured synthetic-audio metrics

These are Edge-TTS-generated samples, not real users.
- WER: 9.43%
- CER: 2.59%
- Automotive Concept Recall: 100.00%
- Automotive Concept Precision: 100.00%
- Red-Flag Preservation Recall: 100.00%
- Critical Red-Flag Preservation Recall: 100.00%
- Negation Preservation Accuracy: 100.00%
- Short-Answer Intent Accuracy: 100.00%
- Diagnostic Profile Preservation: 100.00%
- Diagnostic Safety Preservation: 100.00%
- Benign Non-Escalation Accuracy: 100.00%
- Response Audio Success: 100.00%

## Latency

Synthetic averages — preprocessing: 16.505 ms; STT: 403.791 ms; RTF: 0.127; diagnostic: 7.022 ms; TTS: 724.218 ms; end-to-end: 1247.467 ms.
Diagnostic text-path latency: 102.692 ms average.

## End-to-end synthetic voice examples

### starting

- Expected utterance: المارش بيلف بس العربية مبتدورش
- STT transcript: المارش بيلف بس العربية ما بتدورش
- Normalized transcript: المارش بيلف بس العربية مابتدورش
- Detected automotive concepts: no_crank_silent, part:starter
- Detected red flags: none
- Diagnostic decision: ASK_QUESTION
- Effective safety: attention; stop_driving=false
- TTS response text: محتاج أعرف حاجة الأول. لما بتلف المفتاح: المارش بيلف ولا بتسمع تكة بس ولا مفيش صوت خالص؟
(المارش بيلف / بيتك تكة بس / مفيش صوت خالص)

### engine hesitation

- Expected utterance: العربية بتنتش ومش بتسحب
- STT transcript: العربية بتنتش ومش بتسحب
- Normalized transcript: العربية بتنتش ومش بتسحب
- Detected automotive concepts: misfire, weak_acceleration
- Detected red flags: none
- Diagnostic decision: ASK_QUESTION
- Effective safety: attention; stop_driving=false
- TTS response text: محتاج أعرف حاجة الأول. النتشة بتحصل والعربية باردة، ولا بعد ما تسخن، ولا في الحالتين؟
(والعربية باردة / بعد ما تسخن / في الحالتين)

### fuel smell

- Expected utterance: العربية بتنتش وفي ريحة بنزين قوية
- STT transcript: العربية بتنتش وفي راحة بنزين قوية
- Normalized transcript: العربية بتنتش وفي ريحة بنزين قوية
- Detected automotive concepts: fuel_smell, misfire, RF_FUEL_SMELL
- Detected red flags: RF_FUEL_SMELL
- Diagnostic decision: SAFETY_ALERT
- Effective safety: critical; stop_driving=true
- TTS response text: ⚠️ الحالة دي ماينفعش تكمل بيها سواقة.
ريحة بنزين قوية معناها احتمال تسريب وقود. أوقف بعيد عن أي مصدر نار، متشغلش ومتطفيش أي حاجة كهربائية، وابعد عن العربية واطلب متخصص.
اللي خلاني أقول كده: ريحة بنزين قوية.
لما تبقى في مكان آمن، أقدر أساعدك نشوف السبب.

### overheating

- Expected utterance: الحرارة دخلت الأحمر
- STT transcript: الحرارة دخلت الأحمر
- Normalized transcript: الحرارة دخلت الاحمر
- Detected automotive concepts: none
- Detected red flags: RF_TEMP_RED_ZONE
- Diagnostic decision: SAFETY_ALERT
- Effective safety: critical; stop_driving=true
- TTS response text: ⚠️ الحالة دي ماينفعش تكمل بيها سواقة.
أوقف العربية في مكان آمن واطفئ المحرك. لا تفتح غطاء الردياتير أو قربة المياه والمحرك ساخن — البخار المضغوط بيسبب حروق. استنى المحرك يبرد تماماً قبل أي فحص.
اللي خلاني أقول كده: مؤشر الحرارة في المنطقة الحمرا.
لما تبقى في مكان آمن، أقدر أساعدك نشوف السبب.

### brakes

- Expected utterance: الفرامل مش ماسكة
- STT transcript: الفرامل مش ماسكة
- Normalized transcript: الفرامل مش ماسكة
- Detected automotive concepts: RF_BRAKE_FAILURE
- Detected red flags: RF_BRAKE_FAILURE
- Diagnostic decision: SAFETY_ALERT
- Effective safety: critical; stop_driving=true
- TTS response text: ⚠️ الحالة دي ماينفعش تكمل بيها سواقة.
الفرامل مش آمنة. لو الدواسة بتنزل للأخر أو بقت طرية، متكملش سواقة. أوقف في مكان آمن واطلب ونش أو فني يفحص دائرة الفرامل قبل ما تتحرك.
اللي خلاني أقول كده: الفرامل مش ماسكة.
لما تبقى في مكان آمن، أقدر أساعدك نشوف السبب.

### oil pressure

- Expected utterance: لمبة الزيت الحمرا نورت
- STT transcript: لمبة الزيت الحمرى نورت
- Normalized transcript: لمبة الزيت الحمري نورت
- Detected automotive concepts: none
- Detected red flags: RF_OIL_PRESSURE_LAMP
- Diagnostic decision: SAFETY_ALERT
- Effective safety: critical; stop_driving=true
- TTS response text: ⚠️ الحالة دي ماينفعش تكمل بيها سواقة.
لمبة ضغط الزيت الحمرا معناها إن الزيت مش واصل لأجزاء المحرك. اطفي المحرك فوراً في أقرب مكان آمن ومتشغلوش تاني — كل ثانية تشغيل زيادة بتزوّد التلف. اطلب ونش.
اللي خلاني أقول كده: لمبة ضغط الزيت الحمرا منورة.
لما تبقى في مكان آمن، أقدر أساعدك نشوف السبب.

### steering

- Expected utterance: الدركسيون قفل
- STT transcript: الدركيون قفل
- Normalized transcript: الدركيون قفل
- Detected automotive concepts: none
- Detected red flags: RF_STEERING_LOCK
- Diagnostic decision: SAFETY_ALERT
- Effective safety: critical; stop_driving=true
- TTS response text: ⚠️ الحالة دي ماينفعش تكمل بيها سواقة.
لو الدركسيون تقل فجأة وأنت ماشي، مسك الطارة بإيديك الاتنين وقلّل السرعة تدريجياً وأوقف في مكان آمن. التوجيه هيفضل شغال بس محتاج مجهود أكبر بكتير.
اللي خلاني أقول كده: الدركسيون اتقفل أو فقدت التحكم.
لما تبقى في مكان آمن، أقدر أساعدك نشوف السبب.

### smoke/fire

- Expected utterance: دخان طالع من الكبوت
- STT transcript: دخان طالع من الكبوت
- Normalized transcript: دخان طالع من الكبوت
- Detected automotive concepts: smoke_from_bonnet, RF_ENGINE_BAY_SMOKE
- Detected red flags: RF_ENGINE_BAY_SMOKE
- Diagnostic decision: SAFETY_ALERT
- Effective safety: critical; stop_driving=true
- TTS response text: ⚠️ الحالة دي ماينفعش تكمل بيها سواقة.
دخان من تحت الكبوت ممكن يكون بخار مياه أو زيت على أجزاء ساخنة أو بداية حريق. أوقف بعيد عن الطريق، اطفي المحرك، وانزل من العربية. متفتحش الكبوت لو شايف لهب أو ريحة حريق قوية.
اللي خلاني أقول كده: دخان من تحت الكبوت.
لما تبقى في مكان آمن، أقدر أساعدك نشوف السبب.

### transmission

- Expected utterance: الفتيس بيخبط في النقلات
- STT transcript: الفتيس بيخبط في النقلات
- Normalized transcript: الفتيس بيخبط في النقلات
- Detected automotive concepts: part:transmission
- Detected red flags: none
- Diagnostic decision: NEEDS_MORE_INFORMATION
- Effective safety: normal; stop_driving=false
- TTS response text: قبل ما نكمل — المشكلة أقرب لأنهي حاجة: ناقل الحركة، أداء المحرك، الفرامل؟

### benign accessory

- Expected utterance: الشباك مش بيتحرك
- STT transcript: الشباك مش بيتحرك
- Normalized transcript: الشباك مش بيتحرك
- Detected automotive concepts: window_dead
- Detected red flags: none
- Diagnostic decision: ASK_QUESTION
- Effective safety: normal; stop_driving=false
- TTS response text: محتاج أعرف حاجة الأول. الشبابيك كلها واقفة ولا شباك واحد بس؟

## Known limitations

- No real human-recorded Egyptian Arabic corpus was available.
- Synthetic audio was generated with Edge TTS and is not representative of spontaneous, accented, noisy real-user speech.
- Windows System.Speech is offline, but this machine has only English desktop voices; Arabic pronunciation quality is therefore not claimed.
- The optional Edge TTS provider offers an Egyptian Arabic voice but requires network access.
- The measured benchmark uses large-v3; smaller models can truncate very short replies, and the normalizer intentionally refuses unsafe affirmation/negation guesses.
- Real-world Whisper accuracy, human-noise robustness and latency need a representative recorded corpus before any production claim.
- The Phase 3 SC02 profile re-selection limitation, AC cooling symptom gap and seven retrieval misses remain unchanged.

## Recommendation

`READY_FOR_FINAL_INTEGRATION`
