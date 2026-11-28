# Bot-b-o
# 🌌 Chú Thuật Hồi Chiến (JJK) — module game cho bot

> **Fan-made, phi lợi nhuận, không liên kết với chủ sở hữu bản quyền Jujutsu Kaisen.**
> Nội dung (tên, ảnh, GIF) có thể bị gỡ ngay nếu chủ sở hữu yêu cầu.

## Cài đặt
1. Chép thư mục `jjk/` vào cùng cấp với `main.py`; thay `main.py`, `game_hub.py`, `profile_cog.py` bằng bản đã sửa.
2. `main.py` nạp module bằng `("jjk", False)`. Cần `discord.py >= 2.0` (và `aiohttp` nếu dùng tìm GIF).
3. Dữ liệu người chơi nằm trong `bot.db[uid]["jjk"]` (cùng file JSON hiện có), sao lưu theo cơ chế sẵn của bot.

## Lệnh
| Lệnh | Tác dụng |
|---|---|
| `!jjk` (alias `!chuthuat`) | Menu nút bấm: Tạo phòng • Tham gia phòng • Chọn nhân vật • Đấu với AI • Bảng xếp hạng • Hồ sơ |
| `!jjk hoso [@người]` / `!jjk bxh` | Hồ sơ / bảng xếp hạng |
| `!jjk reload` (admin) | Nạp lại `balance.json`, `characters.json`, `assets.json` không cần restart |
| `!huy` | Huỷ phòng/trận trong kênh (lệnh chung của bot) |
| `!trochoi` | Danh sách game — đã có mục JJK |

## Cách chơi
- **Phòng chờ:** chủ phòng chọn chế độ ở menu; người khác bấm **Tham gia**; **Đổi nhân vật**; **Thêm Bot** để lấp chỗ trống; **Bắt đầu** khi đủ người. Phòng không hoạt động 5 phút tự huỷ.
- **Chế độ:** Tự do (FFA, 2–8) • 1v1 • Đấu đội 2v2/3v3/4v4 (tự chọn đội hoặc chọn 🟦/🟥, thiếu thì bot tự cân) • Boss co-op (Sukuna, Mahito, Jogo; HP boss tăng theo số người).
- **Lượt:** xếp theo tốc độ; mỗi lượt 60s; hết giờ = bỏ lượt, 3 lượt liên tiếp bị loại. Hành động: Đánh thường • Chiêu thức (menu) • Phòng thủ • Hồi CE • Lãnh địa. Chọn mục tiêu bằng menu *Mục tiêu* (liệt kê kẻ còn sống, kèm đồng đội cho chiêu hồi máu). Bấm **Rời trận** = thua, trận vẫn tiếp tục. Người ngoài trận chỉ xem được.
- **Trạng thái:** 💫 choáng • 🔥 bỏng • 🩸 chảy máu • 🔻 giảm thủ • 📉 giảm công • 🛡️/⚔️ tăng thủ/công • 🌿 hồi máu. Có chí mạng, né tránh, hồi chiêu.
- **Lãnh địa:** tốn nhiều CE, kéo dài 3 lượt, đánh **tất trúng** mọi kẻ địch (kèm hiệu ứng). Phòng thủ bằng **Lãnh Địa Đơn Giản** (miễn nhiễm hiệu ứng, -50% sát thương lãnh địa) và **Phản Lãnh Địa** (vô hiệu, chủ lãnh địa mất CE + chịu phản đòn).
- **Xung đột lãnh địa:** khi mở lãnh địa lúc đối phương đang có lãnh địa → mọi bên liên quan có ~10s: bấm **⚡ Dồn chú lực** liên tục, chọn thế (🔺 Tăng chú lực / 🌀 Phản lãnh địa / ⚪ Lãnh địa đơn giản), đồng đội bấm **🤝 Hỗ trợ** góp CE. Sức mạnh = CE còn lại + chỉ số lãnh địa + ngẫu nhiên nhỏ + bonus. Người mạnh nhất giữ lãnh địa; các lãnh địa còn lại (kể cả 3+ cái) bị phá, chịu sát thương và mất CE.
- **Tiến trình:** thắng/thua cho XP, vàng (ví chung của bot) và điểm xếp hạng; nhân vật lên cấp (tối đa 20, +2% chỉ số/cấp). Nhân vật hiếm mở khoá bằng vàng trong *Chọn nhân vật*. Đấu một mình với AI chỉ nhận thưởng giảm, **không** tính điểm xếp hạng.

## Cấu trúc code
```
jjk/
  __init__.py     setup() cho bot.load_extension("jjk")
  config.py       nạp + kiểm tra JSON (lỗi -> giữ cấu hình cũ)
  balance.json    cân bằng: chiến đấu, lãnh địa, cấp độ, độ hiếm, chế độ, boss
  characters.json 15 nhân vật + 3 boss
  assets.json     link ảnh/GIF (mặc định để trống)
  characters.py   dựng Fighter, embed nhân vật/hồ sơ
  battle.py       engine chiến đấu + AI (không phụ thuộc discord, test được)
  domain.py       lãnh địa, xung đột lãnh địa
  lobby.py        phòng chờ + bộ điều phối trận (mỗi kênh một trận độc lập)
  ui.py           embed bảng trận, nút/select, view xung đột, chọn nhân vật
  cog.py          menu, lệnh, bảng xếp hạng
  store.py        lưu dữ liệu người chơi
```

## Thêm nhân vật / lãnh địa
Copy một khối trong `characters.json → characters`, đổi `id`, chỉ số, `moves`, `domain` (hoặc `null`), rồi `!jjk reload`. Không cần sửa code.
- `type` chiêu: `single` • `aoe` • `heal` • `buff_team` • `self`. `effects`: `{status, chance, turns}`.
- `trait` (đặc tính): `stun_resist, dodge, crit, dmg_reduction, def_pierce, negate_chance, hp_regen_pct, ce_regen_bonus, burn_bonus, revive_pct, no_ce, domain_immune, domain_dmg_mult`.
- Lãnh địa: `name, desc, power (sức mạnh khi xung đột), cost, cd, dmg (hệ số sát thương mỗi lượt), effects, duration`.
- Muốn nhân vật khác nhau trong 1 trận: đặt `"same_character": false` trong `balance.json`.

## Ảnh / GIF & bản quyền
- **Chỉ nhúng link trực tiếp** từ nguồn gốc (Tenor, Giphy, trang ảnh công khai) trong `assets.json`. **Không tải về, không re-upload, không chỉnh sửa.**
- Mặc định `assets.json` để trống (bot dùng emoji dự phòng, màu embed theo nhân vật). Điền link: `characters.<id>.image/thumb`, `domains.<id>.gif` (danh sách), `moves.<move_id>.gif`.
- Tự tìm GIF: đặt `gif_search.enabled = true` + biến môi trường `TENOR_API_KEY` hoặc `GIPHY_API_KEY` (đổi `provider`). Không có key/mạng lỗi/link chết → bot vẫn chạy bình thường.
- Gỡ nội dung: xoá link trong `assets.json` rồi `!jjk reload`.
