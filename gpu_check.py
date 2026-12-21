import torch
print("torch", torch.__version__, "hip", torch.version.hip, "available", torch.cuda.is_available())
pick = None
for i in range(torch.cuda.device_count()):
    p = torch.cuda.get_device_properties(i)
    print(i, p.name, round(p.total_memory/2**30, 1), "GiB", getattr(p, "gcnArchName", ""))
    if "9060" in p.name: pick = i
assert pick is not None, "RX 9060 XT not found"
d = torch.device("cuda", pick)
a = torch.randn(2048, 2048)
err = ((a.to(d) @ a.to(d)).cpu() - a @ a).abs().max().item()
x = torch.randn(1, 8, 5, 32, 32)
c = torch.nn.Conv3d(8, 8, 3)
ref = c(x).detach()
err3 = (c.to(d)(x.to(d)).detach().cpu() - ref).abs().max().item()
h = torch.randn(1, 4, 256, 64, device=d, dtype=torch.float16)
att = torch.nn.functional.scaled_dot_product_attention(h, h, h)
print("matmul err", err, "conv3d err", err3, "fp16 attention finite", torch.isfinite(att).all().item())
assert err < 0.05 and err3 < 1e-3 and torch.isfinite(att).all()
print("GPU CHECK PASSED on index", pick)
