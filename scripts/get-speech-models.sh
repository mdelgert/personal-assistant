#!/usr/bin/env bash
# Download the speech models once, about 1 GB. Voice stays off without them.
#   scripts/get-speech-models.sh [folder] [more models from the list below...]
# Kokoro speaks: Kokoro-82M v1.0 by hexgrad, Apache-2.0, converted by thewh1teagle.
# Parakeet listens: Parakeet TDT 0.6B v3 by NVIDIA, CC-BY-4.0, converted by istupakov.
# Whisper can listen instead: by OpenAI, MIT, converted by onnx-community, and for the GPU by Systran
# and Mobius Labs. Settings, Voice downloads one when it is chosen, so naming one here is optional.
set -euo pipefail
folder=${1:-${XDG_DATA_HOME:-$HOME/.local/share}/personal-assistant/speech}
shift || true
hugging=https://huggingface.co
declare -A source=(
  [kokoro]=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
  [parakeet]=$hugging/istupakov/parakeet-tdt-0.6b-v3-onnx/resolve/14bad591109f9512ad41f964d38c55b3c5d4a67e
  [whisper-base]=$hugging/onnx-community/whisper-base/resolve/27a07b4b52b3a4c5886134bb4320e93e1a4bbc7c
  [whisper-small]=$hugging/onnx-community/whisper-small/resolve/36050c46d777d46dc4b5f43f6d90574fc38f8732
  [whisper-large-v3-turbo]=$hugging/onnx-community/whisper-large-v3-turbo/resolve/20ccdf3fb3c2a33b7f66a4da0ce50b4b1c2db0c0
  [faster-whisper-base]=$hugging/Systran/faster-whisper-base/resolve/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66
  [faster-whisper-small]=$hugging/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120
  [faster-whisper-large-v3-turbo]=$hugging/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf
)
for model in "$@"; do
  [ -n "${source[$model]:-}" ] || { echo "Unknown model: $model" >&2; exit 2; }
done
mkdir -p "$folder"
cd "$folder"
while read -r sum file; do
  model=${file%%/*}
  [[ " kokoro parakeet $* " == *" $model "* ]] || continue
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
56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a  faster-whisper-base/config.json
d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9  faster-whisper-base/model.bin
fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab  faster-whisper-base/tokenizer.json
34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913  faster-whisper-base/vocabulary.txt
b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828  faster-whisper-small/config.json
3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671  faster-whisper-small/model.bin
fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab  faster-whisper-small/tokenizer.json
34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913  faster-whisper-small/vocabulary.txt
b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e  faster-whisper-large-v3-turbo/config.json
e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da  faster-whisper-large-v3-turbo/model.bin
7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711  faster-whisper-large-v3-turbo/preprocessor_config.json
297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd  faster-whisper-large-v3-turbo/tokenizer.json
c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1  faster-whisper-large-v3-turbo/vocabulary.json
FILES
chmod -R a+rX "$folder"
echo "The speech models are in $folder"
