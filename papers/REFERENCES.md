# References

Everything the add-on's papers build on, with links to where it was published. Papers by others are linked and not copied: almost all of them are free to read at the links, but their licences do not allow giving out copies.

## The models

These are other people's work. The add-on downloads them from their own sources when *Get AI files* is pressed. They are not part of this repository.

| Model | Used for | Licence | Where |
|---|---|---|---|
| Grounding DINO tiny | finding people | Apache 2.0 | [model](https://huggingface.co/IDEA-Research/grounding-dino-tiny), [paper](https://arxiv.org/abs/2303.05499) |
| SAM 2.1 base plus | following them | Apache 2.0 | [model](https://huggingface.co/facebook/sam2.1-hiera-base-plus), [paper](https://arxiv.org/abs/2408.00714) |
| SAM2Matting | soft outlines | CC BY-NC-SA 4.0, **not for commercial use** | [code](https://github.com/FudanCVL/SAM2Matting), [paper](https://arxiv.org/abs/2606.27339) |
| MatAnyone 2 | a second opinion on outlines | NTU S-Lab 1.0, **not for commercial use** | [code](https://github.com/pq-yang/MatAnyone2), [paper](https://arxiv.org/abs/2512.11782) |
| EoMT with DINOv3, COCO panoptic | the witness that says what is a person | MIT; see its page for DINOv3 | [model](https://huggingface.co/tue-mps/eomt-dinov3-coco-panoptic-large-640), [paper](https://arxiv.org/abs/2503.19108) |
| Depth Anything V2, metric, indoor, large | distances | CC BY-NC 4.0, **not for commercial use** | [model](https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Indoor-Large-hf), [paper](https://arxiv.org/abs/2406.09414) |
| MediaPipe hand landmarks (2023) | points of a hand | Apache 2.0 | [version used](https://huggingface.co/opencv/handpose_estimation_mediapipe), [paper](https://arxiv.org/abs/2006.10214) |
| SAM 3D Body | limbs | SAM License | [code](https://github.com/facebookresearch/sam-3d-body), [ONNX version used](https://huggingface.co/gok11/sam-3d-body-onnx), [paper](https://arxiv.org/abs/2602.15989) |

## Papers, programs and standards

- T. Sobotka. *AgX*, a view transform. Software. <https://github.com/sobotka/AgX> (paper [3](03-stand-in-and-shadows.md), [4](04-rendering-and-results.md))
- D. Barath and others. *MAGSAC++, a fast, reliable and accurate robust estimator.* CVPR 2020. <https://doi.org/10.1109/cvpr42600.2020.00138> (paper [2](02-cutout.md))
- H. Caesar, J. Uijlings, V. Ferrari. *COCO-Stuff: thing and stuff classes in context.* CVPR 2018. <https://arxiv.org/abs/1612.03716> (paper [2](02-cutout.md))
- R. Collins. *A space-sweep approach to true multi-image matching.* CVPR 1996. <https://doi.org/10.1109/cvpr.1996.517097> (paper [2](02-cutout.md))
- Blender Foundation. *Cycles render engine.* Manual. <https://docs.blender.org/manual/en/latest/render/cycles/index.html> (paper [4](04-rendering-and-results.md))
- G. Evangelidis, E. Psarakis. *Parametric image alignment using enhanced correlation coefficient maximization.* IEEE TPAMI, 2008. <https://doi.org/10.1109/tpami.2008.113> (paper [2](02-cutout.md))
- M. Fischler, R. Bolles. *Random sample consensus.* Communications of the ACM, 1981. <https://doi.org/10.1145/358669.358692> (paper [1](01-camera.md))
- K. He, J. Sun, X. Tang. *Guided image filtering.* IEEE TPAMI, 2013. <https://doi.org/10.1109/tpami.2012.213> (paper [2](02-cutout.md))
- K. He, J. Sun. *Fast guided filter.* 2015. <https://arxiv.org/abs/1505.00996> (paper [2](02-cutout.md))
- P. Holland, R. Welsch. *Robust regression using iteratively reweighted least-squares.* 1977. <https://doi.org/10.1080/03610927708827533> (paper [2](02-cutout.md), [3](03-stand-in-and-shadows.md))
- T. Kerssies and others. *Your ViT is secretly an image segmentation model.* CVPR 2025. <https://arxiv.org/abs/2503.19108> (paper [2](02-cutout.md))
- T. Kroeger, R. Timofte, D. Dai, L. Van Gool. *Fast optical flow using dense inverse search.* ECCV 2016. <https://arxiv.org/abs/1603.03590> (paper [2](02-cutout.md))
- A. Levin, D. Lischinski, Y. Weiss. *A closed-form solution to natural image matting.* IEEE TPAMI, 2008. <https://doi.org/10.1109/tpami.2007.1177> (paper [2](02-cutout.md))
- T.-Y. Lin and others. *Microsoft COCO: common objects in context.* 2014. <https://arxiv.org/abs/1405.0312> (paper [2](02-cutout.md))
- S. Liu and others. *Grounding DINO: marrying DINO with grounded pre-training for open-set object detection.* 2023. <https://arxiv.org/abs/2303.05499> (paper [2](02-cutout.md))
- Intel. *Open Image Denoise.* Software. <https://www.openimagedenoise.org/> (paper [4](04-rendering-and-results.md))
- T. Porter, T. Duff. *Compositing digital images.* SIGGRAPH 1984. <https://doi.org/10.1145/800031.808606> (paper [2](02-cutout.md))
- N. Ravi and others. *SAM 2: segment anything in images and videos.* 2024. <https://arxiv.org/abs/2408.00714> (paper [2](02-cutout.md))
- C. Rother, V. Kolmogorov, A. Blake. *GrabCut: interactive foreground extraction using iterated graph cuts.* SIGGRAPH 2004. <https://doi.org/10.1145/1015706.1015720> (paper [2](02-cutout.md))
- M. Roberts and others. *Hypersim: a photorealistic synthetic dataset for holistic indoor scene understanding.* ICCV 2021. <https://arxiv.org/abs/2011.02523> (paper [1](01-camera.md))
- P. K. Sen. *Estimates of the regression coefficient based on Kendall's tau.* JASA, 1968. <https://doi.org/10.1080/01621459.1968.10480934> (paper [3](03-stand-in-and-shadows.md))
- Shen, Jie, Liu, Ding. *SAM2Matting.* ECCV 2026. <https://arxiv.org/abs/2606.27339> (paper [2](02-cutout.md))
- K. Shoemake. *Animating rotation with quaternion curves.* SIGGRAPH 1985. <https://doi.org/10.1145/325334.325242> (paper [1](01-camera.md))
- O. Siméoni and others. *DINOv3.* 2025. <https://arxiv.org/abs/2508.10104> (paper [2](02-cutout.md))
- L. Yang and others. *Depth Anything V2.* 2024. <https://arxiv.org/abs/2406.09414> (paper [2](02-cutout.md))
- P. Yang, Zhou, Hao, Tao. *MatAnyone 2.* CVPR 2026. <https://arxiv.org/abs/2512.11782> (paper [2](02-cutout.md))
- X. Yang and others. *SAM 3D Body.* 2026. <https://arxiv.org/abs/2602.15989> (paper [3](03-stand-in-and-shadows.md))
- F. Zhang and others. *MediaPipe Hands: on-device real-time hand tracking.* 2020. <https://arxiv.org/abs/2006.10214> (paper [3](03-stand-in-and-shadows.md))
- S. Zhuo, T. Sim. *Defocus map estimation from a single image.* Pattern Recognition, 2011. <https://doi.org/10.1016/j.patcog.2011.03.009> (paper [2](02-cutout.md))
