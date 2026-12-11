# 本地运行要点

这些是可复用的起点，不是所有图片的最佳参数，也不要求每次安装所有路线。先核对实际GPU空闲、驱动、磁盘、存储和可下载的模型；不停止他人的服务。

## 传统超分

Spandrel可加载多种架构，但画质由具体权重决定。记录训练任务和退化；RealESRNet与Real-ESRGAN虽同为4倍，也应独立比较。使用输出tile拼接时保留上下文并裁回tile核心；SwinIR还需核对window对齐。先用实际模型验证小图，不只验证模拟卷积。

[Real-ESRGAN官方代码](https://github.com/xinntao/Real-ESRGAN)、[SwinIR官方代码](https://github.com/JingyunLiang/SwinIR)、[Spandrel](https://github.com/chaiNNer-org/spandrel)。

## SeedVR2静态图

作者模型与CLI集成分开记录版本：[作者仓库](https://github.com/ByteDance-Seed/SeedVR)、[CLI集成](https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler)。不要从集成器名字推定当前官方版本行为。

一次已核对的静态图起点是3B标准权重、batch_size=1、固定seed、input/latent noise=0，先用LAB校色；CPU offload和VAE tiling控制显存。它仍会改动边缘和颜色，不等于没有幻觉。7B、Sharp、量化或校色方式改变均另列候选。

CLI的`resolution`是短边，`max_resolution`限制任意边；不是任意指定宽高。核对实际输出和内部补边裁回。存储为FP16的权重不保证推理也为FP16，日志可能显示统一BF16；分别记录。

例如，先从本次选定提交的`--help`核实这些参数是否存在，再用实际路径调用：

```bash
python /path/to/inference_cli.py /path/to/input.png \
  --output /path/to/output.png --output_format png \
  --model_dir /path/to/verified-models \
  --dit_model seedvr2_ema_3b_fp16.safetensors \
  --resolution 4096 --max_resolution 4096 --batch_size 1 --seed 42 \
  --input_noise_scale 0 --latent_noise_scale 0 --color_correction lab \
  --dit_offload_device cpu --vae_offload_device cpu --tensor_offload_device cpu \
  --blocks_to_swap 16 --vae_encode_tiled --vae_decode_tiled \
  --vae_encode_tile_size 512 --vae_decode_tile_size 512 \
  --vae_encode_tile_overlap 64 --vae_decode_tile_overlap 64 \
  --attention_mode sdpa
```

这是方形输入的4K示例；其他比例按目标短/长边换参数。offload、tile和swap数量需要实测，不保证24GB运行任意尺寸。成功后检查目标PNG真实尺寸和内容，不只看退出0。

## Kandinsky ImageSR 2.0

[官方pipeline](https://github.com/kandinskylab/kandinsky-image-sr)和[模型卡](https://huggingface.co/kandinskylab/Kandinsky-ImageSR-2.0)支持x1/x2/x4。确认安装版本与权重revision匹配，使用专用SR pipeline，不照模型页自动生成的通用示例。

2026-12核对的实现要求Diffusers0.41+，与较旧SeedVR2集成使用的依赖可能冲突，宜分环境。首轮采用原始BF16、默认SDPA，不先启用编译/量化。`creativity=0`和默认中档可作不同候选；不是通用的保真保证。x4默认中档t=0.244，不能任意把x1/x2的t照搬到x4。

该次源码用VAE latent mode且不注入随机噪声；后续版本需重查，不能凭“扩散模型”三字预设它一定随机。分块输出边长、overlap和输入预处理都要保留。

## 组合与回退

两张增强结果逐像素混合前先查对齐、颜色及内容变化。混合不能恢复已丢失的正确字符，可能引入重影。已测单路线不能作为未经运行的混合或多模型串联的证据。

对文字图，优先选字/箭头正确的结果；源文件重导出或矢量重建通常更值得考虑。对照片，观察新增细节是否改变身份或材质。路线不合适时回到基线或保守结果，不只提高增强强度。
