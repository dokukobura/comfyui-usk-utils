import argparse
import os
import json
from safetensors import safe_open

# ダミーのプロファイルデータ（JSONがない環境でもテストできるように内蔵）
DUMMY_ASPECT_RATIOS = {
    "1:1 (Square)": {"sdxl_w": 1024, "sdxl_h": 1024, "sd15_w": 512, "sd15_h": 512},
    "3:4 (Portrait)": {"sdxl_w": 896, "sdxl_h": 1152, "sd15_w": 512, "sd15_h": 768},
    "4:3 (Landscape)": {"sdxl_w": 1152, "sdxl_h": 896, "sd15_w": 768, "sd15_h": 512}
}

DUMMY_PROMPT_PROFILES = {
    "Pony": "score_9, score_8_up, score_7_up, score_6_up, source_anime,",
    "Illustrious": "masterpiece, best quality, ultra-detailed, illustration,",
    "Animagine": "masterpiece, best quality, very aesthetic, absurdres,",
    "NoobAI / NAI": "masterpiece, best quality, newest, highres,",
    "Real / Photo": "RAW photo, masterpiece, best quality, ultra realistic, 8k uhd, dslr,"
}

def simulate_routing(safetensors_path, aspect_ratio="3:4 (Portrait)", prompt_profile="Auto-Detect"):
    print(f"\n{'='*50}")
    print(f"🔍 テスト対象: {os.path.basename(safetensors_path)}")
    print(f"📐 選択アスペクト比: {aspect_ratio}")
    print(f"📝 選択プロンプトモード: {prompt_profile}")
    print(f"{'='*50}\n")

    if not os.path.exists(safetensors_path):
        print("❌ エラー: 指定されたファイルが見つかりません。")
        return

    model_type = "SD1.5"
    lineage = "標準構造"
    has_vae = False
    filename = os.path.basename(safetensors_path).lower()

    # --- 1. オフライン判定ロジック ---
    try:
        with safe_open(safetensors_path, framework="pt", device="cpu") as f:
            keys = f.keys()
            has_vae = any(k.startswith("first_stage_model.") for k in keys)
            
            if any(k.startswith("conditioner.embedders.") for k in keys):
                model_type = "SDXL"
                metadata = f.metadata()
                meta_str = json.dumps(metadata, ensure_ascii=False).lower() if metadata else ""
                combined_hints = filename + " " + meta_str

                if "illustrious" in combined_hints or "il-" in filename:
                    lineage = "Illustrious系"
                elif "pony" in combined_hints or "score_9" in combined_hints:
                    lineage = "Pony系"
                elif "animagine" in combined_hints:
                    lineage = "Animagine系"
                elif "noobai" in combined_hints or "nai" in combined_hints:
                    lineage = "NoobAI/NAI系"
                else:
                    te1_embed_key = "conditioner.embedders.0.transformer.text_model.embeddings.token_embedding.weight"
                    if te1_embed_key in keys:
                        vocab_size = f.get_slice(te1_embed_key).get_shape()[0]
                        if vocab_size > 49408:
                            lineage = f"語彙拡張モデル (Vocab: {vocab_size})"
    except Exception as e:
        print(f"❌ ヘッダー解析エラー: {e}")
        return

    # --- 2. 出力結果のシミュレーション ---
    print("✅ 【判定結果】")
    print(f"  ▶ モデル系統: {model_type} ({lineage})")
    
    if has_vae:
        print("  ▶ VAE: 内蔵あり (VAEピンから出力可能)")
    else:
        print("  ▶ VAE: 内蔵なし ⚠️ (外部のVAE Loaderが必要です)")

    # --- 3. プロンプトの解決 ---
    base_prompt = ""
    if prompt_profile == "Auto-Detect":
        if lineage == "Pony系": base_prompt = DUMMY_PROMPT_PROFILES["Pony"]
        elif lineage == "Illustrious系" or "語彙拡張" in lineage: base_prompt = DUMMY_PROMPT_PROFILES["Illustrious"]
        elif lineage == "Animagine系": base_prompt = DUMMY_PROMPT_PROFILES["Animagine"]
        elif lineage == "NoobAI/NAI系": base_prompt = DUMMY_PROMPT_PROFILES["NoobAI / NAI"]
    else:
        base_prompt = DUMMY_PROMPT_PROFILES.get(prompt_profile, "")

    print(f"  ▶ 解決されたベースプロンプト:\n    「{base_prompt if base_prompt else '(なし)'}」")

    # --- 4. 解像度の解決 ---
    ar_data = DUMMY_ASPECT_RATIOS.get(aspect_ratio, {"sdxl_w": 1024, "sdxl_h": 1024, "sd15_w": 512, "sd15_h": 512})
    width = ar_data["sdxl_w"] if model_type == "SDXL" else ar_data["sd15_w"]
    height = ar_data["sdxl_h"] if model_type == "SDXL" else ar_data["sd15_h"]
    
    print(f"  ▶ 最適解像度 (Latent): {width} x {height}")
    print(f"\n{'='*50}\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load&Routeノードのオフラインテスト")
    parser.add_argument("file", type=str, help="テストしたいsafetensorsファイルのパス")
    parser.add_argument("--ar", type=str, default="3:4 (Portrait)", help="テストするアスペクト比")
    parser.add_argument("--prompt", type=str, default="Auto-Detect", help="テストするプロンプトモード")
    args = parser.parse_args()

    simulate_routing(args.file, args.ar, args.prompt)