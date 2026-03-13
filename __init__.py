from .usk_smart_loader import USK_SmartCheckpointLoader

# ComfyUIのシステムに登録するノードのクラス
NODE_CLASS_MAPPINGS = {
    "USK_SmartCheckpointLoader": USK_SmartCheckpointLoader
}

# ComfyUIの画面上(UI)で表示されるノードの表示名
NODE_DISPLAY_NAME_MAPPINGS = {
    "USK_SmartCheckpointLoader": "USK Smart Checkpoint Loader"
}

__all__ = ['NODE_CLASS_MAPPINGS', 'NODE_DISPLAY_NAME_MAPPINGS']