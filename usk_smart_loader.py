import os
import json
import torch
import folder_paths
import comfy.sd
from safetensors import safe_open

# JSON設定ファイルの読み込み関数
def load_json_config(filename):
    current_dir = os.path.dirname(os.path.realpath(__file__))
    file_path = os.path.join(current_dir, filename)
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

class USK_SmartCheckpointLoader:
    @classmethod
    def INPUT_TYPES(cls):
        # 起動時にJSONを読み込んでプルダウンのリストを生成
        cls.aspect_ratios = load_json_config("aspect_ratios.json")
        cls.prompt_profiles = load_json_config("prompt_profiles.json")
        
        ar_list = list(cls.aspect_ratios.keys()) if cls.aspect_ratios else ["1:1 (Square)"]
        prompt_list = list(cls.prompt_profiles.keys()) if cls.prompt_profiles else ["Auto-Detect", "None"]

        return {
            "required": {
                "ckpt_name": (folder_paths.get_filename_list("checkpoints"), ),
                "aspect_ratio": (ar_list, ),
                "prompt_profile": (prompt_list, )
            }
        }

    RETURN_TYPES = ("MODEL", "CLIP", "VAE", "LATENT", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("MODEL", "CLIP", "VAE", "LATENT", "BASE_PROMPT", "MODEL_TYPE", "INFO_TEXT")
    FUNCTION = "load_and_route"
    CATEGORY = "USK-Utils"

    def load_and_route(self, ckpt_name, aspect_ratio, prompt_profile):
        ckpt_path = folder_paths.get_full_path("checkpoints", ckpt_name)
        if not ckpt_path:
            raise ValueError(f"指定されたモデルが見つかりません: {ckpt_name}")

        # --- 1. オフライン判定ロジック ---
        model_type = "SD1.5" # デフォルト
        lineage = "標準構造"
        has_vae = False
        vocab_size = 0

        filename = os.path.basename(ckpt_path).lower()

        try:
            with safe_open(ckpt_path, framework="pt", device="cpu") as f:
                keys = f.keys()
                
                # VAEの有無チェック
                has_vae = any(k.startswith("first_stage_model.") for k in keys)
                
                # SDXLかどうかのチェック
                if any(k.startswith("conditioner.embedders.") for k in keys):
                    model_type = "SDXL"
                    
                    # メタデータ解析
                    metadata = f.metadata()
                    meta_str = json.dumps(metadata, ensure_ascii=False).lower() if metadata else ""
                    combined_hints = filename + " " + meta_str

                    # 系統判定
                    if "illustrious" in combined_hints or "il-" in filename:
                        lineage = "Illustrious系"
                    elif "pony" in combined_hints or "score_9" in combined_hints:
                        lineage = "Pony系"
                    elif "animagine" in combined_hints:
                        lineage = "Animagine系"
                    elif "noobai" in combined_hints or "nai" in combined_hints:
                        lineage = "NoobAI/NAI系"
                    else:
                        # 語彙数チェック(Illustriousなどの拡張モデル用)
                        te1_embed_key = "conditioner.embedders.0.transformer.text_model.embeddings.token_embedding.weight"
                        if te1_embed_key in keys:
                            shape = f.get_slice(te1_embed_key).get_shape()
                            vocab_size = shape[0]
                            if vocab_size > 49408:
                                lineage = f"語彙拡張モデル (Vocab: {vocab_size})"
        except Exception as e:
            print(f"[USK Smart Loader] ヘッダー解析エラー: {e}")

        # --- 2. メッセージと警告の組み立て ---
        info_msgs = []
        info_msgs.append(f"🤖 [モデル系統]: {model_type} ({lineage})")
        
        if not has_vae:
            warning_msg = "⚠️ 警告: このモデルにはVAEが内蔵されていません。外部の『VAE Loader』を使用してください。"
            info_msgs.append(warning_msg)
            print(f"\033[93m[USK Smart Loader] {warning_msg}\033[0m") # コンソールに黄色で警告

        # --- 3. プロンプトの解決 ---
        base_prompt = ""
        if prompt_profile == "Auto-Detect":
            if lineage == "Pony系":
                base_prompt = self.prompt_profiles.get("Pony", "")
            elif lineage == "Illustrious系" or "語彙拡張" in lineage:
                base_prompt = self.prompt_profiles.get("Illustrious", "")
            elif lineage == "Animagine系":
                base_prompt = self.prompt_profiles.get("Animagine", "")
            elif lineage == "NoobAI/NAI系":
                base_prompt = self.prompt_profiles.get("NoobAI / NAI", "")
            else:
                base_prompt = ""
        else:
            base_prompt = self.prompt_profiles.get(prompt_profile, "")

        if base_prompt:
            info_msgs.append(f"✨ [自動付与タグ]: 適用あり")

        # --- 4. 解像度(Latent)の解決 ---
        ar_data = self.aspect_ratios.get(aspect_ratio, {"sdxl_w": 1024, "sdxl_h": 1024, "sd15_w": 512, "sd15_h": 512})
        if model_type == "SDXL":
            width, height = ar_data["sdxl_w"], ar_data["sdxl_h"]
        else:
            width, height = ar_data["sd15_w"], ar_data["sd15_h"]
        
        info_msgs.append(f"📏 [最適解像度]: {width} x {height}")

        # ComfyUIのLatentフォーマットを作成 (バッチサイズ1, チャンネル4)
        latent = {"samples": torch.zeros([1, 4, height // 8, width // 8])}

        # --- 5. 実際のモデルロード (ComfyUIの標準機能を使用) ---
        print(f"[USK Smart Loader] {ckpt_name} をロード中...")
        out = comfy.sd.load_checkpoint_guess_config(
            ckpt_path, 
            output_vae=True, 
            output_clip=True, 
            embedding_directory=folder_paths.get_folder_paths("embeddings")
        )
        # out は (MODEL, CLIP, VAE, CLIP_VISION) のタプル
        model_obj, clip_obj, vae_obj, _ = out

        # 最終的なINFOテキストを結合
        info_text = "\n".join(info_msgs)

        return (model_obj, clip_obj, vae_obj, latent, base_prompt, model_type, info_text)