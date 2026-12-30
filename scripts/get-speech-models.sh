#!/usr/bin/env bash
# Download the speech models once, about 1 GB. Voice stays off without them.
#   scripts/get-speech-models.sh [folder]
# Speech to text: Parakeet TDT 0.6B v3 by NVIDIA, CC-BY-4.0, converted by istupakov.
# Text to speech: Supertonic 3 by Supertone, OpenRAIL-M, which forbids some harmful uses.
set -euo pipefail
folder=${1:-${XDG_DATA_HOME:-$HOME/.local/share}/personal-assistant/speech}
parakeet=istupakov/parakeet-tdt-0.6b-v3-onnx/resolve/14bad591109f9512ad41f964d38c55b3c5d4a67e
supertonic=Supertone/supertonic-3/resolve/3cadd1ee6394adea1bd021217a0e650ede09a323
mkdir -p "$folder"
cd "$folder"
while read -r sum file; do
  echo "$sum  $file" | sha256sum --check --status 2>/dev/null && continue
  source=${file%%/*}
  mkdir -p "$(dirname "$file")"
  echo "Downloading $file"
  curl -fL --progress-bar -o "$file.part" "https://huggingface.co/${!source}/${file#*/}"
  echo "$sum  $file.part" | sha256sum --check --status || { echo "$file isn't what was expected" >&2; exit 1; }
  mv "$file.part" "$file"
done <<'FILES'
eaab520009b972fb278a2ecdadb80661031aac7d14cda8b23b6a89eefe1ddd1c  parakeet/config.json
4a4a463225c6fb65618ce2d26b4a38e825a372a170b7dcbc1cd23a3e6d6dc5b0  parakeet/decoder_joint-model.int8.onnx
9aae7296cc0207f48dab8f983a8a359ec21cf7bdc224d0e70af1a817681cc441  parakeet/encoder-model.int8.onnx
52a876971ab68a567d3654ae5790234601146ca2808381204e00fdc5b99a3c07  parakeet/nemo128.onnx
d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d  parakeet/vocab.txt
0d944a9110fed9a9602d60e0423a272903e7bd21ab060490774efc77c2275e9f  supertonic/LICENSE
c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db  supertonic/onnx/duration_predictor.onnx
c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff  supertonic/onnx/text_encoder.onnx
42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09  supertonic/onnx/tts.json
9bf7346e43883a81f8645c81224f786d43c5b57f3641f6e7671a7d6c493cb24f  supertonic/onnx/unicode_indexer.json
883ac868ea0275ef0e991524dc64f16b3c0376efd7c320af6b53f5b780d7c61c  supertonic/onnx/vector_estimator.onnx
085de76dd8e8d5836d6ca66826601f615939218f90e519f70ee8a36ed2a4c4ba  supertonic/onnx/vocoder.onnx
bbdec6ee00231c2c742ad05483df5334cab3b52fda3ba38e6a07059c4563dbc2  supertonic/voice_styles/F1.json
FILES
chmod -R a+rX "$folder"
echo "The speech models are in $folder"
