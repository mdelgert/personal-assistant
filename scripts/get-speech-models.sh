#!/usr/bin/env bash
# Download the speech models once, about 1 GB. Voice stays off without them.
#   scripts/get-speech-models.sh [folder] [whisper-base|whisper-small|whisper-large-v3-turbo]
# Kokoro speaks: Kokoro-82M v1.0 by hexgrad, Apache-2.0, converted by thewh1teagle.
# Parakeet listens: Parakeet TDT 0.6B v3 by NVIDIA, CC-BY-4.0, converted by istupakov.
# Whisper can listen instead: by OpenAI, MIT, converted by onnx-community. Name one to add it, then
# set PA_LISTENER to the same name.
set -euo pipefail
folder=${1:-${XDG_DATA_HOME:-$HOME/.local/share}/personal-assistant/speech}
whisper=${2:-}
hugging=https://huggingface.co
declare -A source=(
  [kokoro]=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
  [parakeet]=$hugging/istupakov/parakeet-tdt-0.6b-v3-onnx/resolve/14bad591109f9512ad41f964d38c55b3c5d4a67e
  [whisper-base]=$hugging/onnx-community/whisper-base/resolve/27a07b4b52b3a4c5886134bb4320e93e1a4bbc7c
  [whisper-small]=$hugging/onnx-community/whisper-small/resolve/36050c46d777d46dc4b5f43f6d90574fc38f8732
  [whisper-large-v3-turbo]=$hugging/onnx-community/whisper-large-v3-turbo/resolve/20ccdf3fb3c2a33b7f66a4da0ce50b4b1c2db0c0
)
[ -z "$whisper" ] || [ -n "${source[$whisper]:-}" ] || { echo "Unknown model: $whisper" >&2; exit 2; }
mkdir -p "$folder"
cd "$folder"
while read -r sum file; do
  model=${file%%/*}
  case $model in kokoro | parakeet | "$whisper") ;; *) continue ;; esac
  echo "$sum  $file" | sha256sum --check --status 2>/dev/null && continue
  mkdir -p "$(dirname "$file")"
  echo "Downloading $file"
  curl -fL --progress-bar -o "$file.part" "${source[$model]}/${file#*/}"
  echo "$sum  $file.part" | sha256sum --check --status || { echo "$file isn't what was expected" >&2; exit 1; }
  mv "$file.part" "$file"
done <<'FILES'
7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5  kokoro/kokoro-v1.0.onnx
bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d  kokoro/voices-v1.0.bin
eaab520009b972fb278a2ecdadb80661031aac7d14cda8b23b6a89eefe1ddd1c  parakeet/config.json
4a4a463225c6fb65618ce2d26b4a38e825a372a170b7dcbc1cd23a3e6d6dc5b0  parakeet/decoder_joint-model.int8.onnx
9aae7296cc0207f48dab8f983a8a359ec21cf7bdc224d0e70af1a817681cc441  parakeet/encoder-model.int8.onnx
52a876971ab68a567d3654ae5790234601146ca2808381204e00fdc5b99a3c07  parakeet/nemo128.onnx
d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d  parakeet/vocab.txt
f4d0608f7d918166da7edb3e188de5ef1bfe70d9802e785d271fd88111e9cf4b  whisper-base/config.json
fa3ef9902734ce5ae6f9ef2bdb2ba9a6c4b5785b09f4f420ce036573dc9d090b  whisper-base/onnx/decoder_model_merged_int8.onnx
ca6177401f86a2c6b4dc5f7fc02fbca680678906bd0c22f6d89f0b80f124253f  whisper-base/onnx/encoder_model_int8.onnx
50d6a919f0a0601d56a04eb583c780d18553aa388254ba3158eb6a00f13e2c1a  whisper-base/vocab.json
9715fd2243b6f06a5858b5e32950d2853f73dd5bc201aafcf76f5082a2d8acd1  whisper-base/added_tokens.json
457854d452f17661e197d74aee12b8e74fb75ba30ebfaa7426d0d61ea1e08a18  whisper-small/config.json
ec07c3cbb64172c39791e26ee870a65ac22b458c36722bfe2776b3dbf741e0c9  whisper-small/onnx/decoder_model_merged_int8.onnx
2601c9eb2d345c5916d4576d36f663a7c96589740fb2273828c48c3fc2c7db75  whisper-small/onnx/encoder_model_int8.onnx
50d6a919f0a0601d56a04eb583c780d18553aa388254ba3158eb6a00f13e2c1a  whisper-small/vocab.json
9715fd2243b6f06a5858b5e32950d2853f73dd5bc201aafcf76f5082a2d8acd1  whisper-small/added_tokens.json
35cd83669f75bc2867f3b3a4461850392d5e308cd6ea951c3700539883c28df1  whisper-large-v3-turbo/config.json
61481bd3be3a445d5a4b9070e8f8b2c6cc4fbbbbdc9f0e7ed048a132b8b84e0d  whisper-large-v3-turbo/onnx/decoder_model_merged_int8.onnx
e44c0d5cfcc6ad283011602a738fa28dfa1ad7f7540c9503205479072a9cc1ef  whisper-large-v3-turbo/onnx/encoder_model_int8.onnx
e2aa043ef015641d363d8288e7c241c85e36a5c761fb303598e0710233344387  whisper-large-v3-turbo/vocab.json
3c51f66c4c21f9e126970078f11ae77a78c74aee8df606ee9daba86e467108e0  whisper-large-v3-turbo/added_tokens.json
FILES
chmod -R a+rX "$folder"
echo "The speech models are in $folder"
