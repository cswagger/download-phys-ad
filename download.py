from huggingface_hub import snapshot_download

snapshot_download(
    repo_id="guoliz/Phys-AD",
    repo_type="dataset",
    local_dir="/tmp2/b11902027/Phys-AD",  # Change to your desired path
    local_dir_use_symlinks=False,
    resume_download=True,
    allow_patterns=["*.zip", "*.md"], 
)

