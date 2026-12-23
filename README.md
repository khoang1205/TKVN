# Máy chủ Wartune Reborn

Máy chủ Python (asyncio) cho máy khách Flash của **Legend Online / Wartune** (7Road). Máy chủ tạo gói tin từ cơ sở dữ liệu và dữ liệu mẫu của game. Dự án này thay thế chương trình chuyển tiếp gói tin viết bằng Node ở đường dẫn cũ `D:\wartune\server-relay`.

## Khởi động trên Windows

1. Đặt thư mục CDN đã giải nén cạnh thư mục dự án. Có thể chỉ định đường dẫn khác qua biến môi trường `WARTUNE_CDN_DIR`. Máy chủ cần bản `tempinfos.xml` tiếng Anh trong `data\templates` nếu cơ sở dữ liệu chưa có dữ liệu mẫu.
2. Bấm đúp [CHAY_WARTUNE.bat](CHAY_WARTUNE.bat). Lần đầu cần Internet để chuẩn bị Python và các thư viện, PHP và Ruffle. Các gói PHP và Ruffle được lưu trong `.wartune-tools`.
3. Launcher tự mở [cổng Wartune](http://127.0.0.1:8090/). Chọn **Tạo tài khoản**, sau đó chọn **Vào game**. Trình duyệt dùng Ruffle. Trang chơi cũng cung cấp liên kết cho Flash Player Projector.

Giữ cửa sổ lệnh mở trong lúc chạy. Nhấn **Ctrl+C** để dừng cả bộ. Launcher cục bộ dùng SQLite và mở các cổng trên `127.0.0.1`. Lần đầu chạy, máy chủ tự tạo bảng dữ liệu và khóa RSA.

| Thành phần | Địa chỉ mặc định | Vai trò |
|---|---|---|
| Máy chủ Python | Cổng 8080, 5000, 5001 và 843 | API, kết nối game, WebSocket và chính sách Flash |
| Portal PHP | Cổng 8090 | Tài khoản, danh sách máy chủ, vé đăng nhập và `config.xml` |
| CDN và tài nguyên game | `/cdn/` và `/game/` trên cổng 8090 | SWF, hình ảnh, dữ liệu mẫu và `language.txt` |

Nếu Windows không mở được một cổng mặc định của portal, HTTP, game hoặc WebSocket, launcher tự chọn cổng dự phòng và hiển thị số cổng trong cửa sổ lệnh. Nếu cổng portal đổi, trình duyệt sẽ mở địa chỉ mới. Cổng được cấu hình thủ công cần mở được.

Nhật ký portal nằm trong `logs\portal.log`. Dùng `CHAY_WARTUNE.bat --no-browser` để tự mở trình duyệt hoặc `CHAY_WARTUNE.bat --server-only` để chỉ chạy máy chủ Python.


## Staging một chạm

Bấm đúp [STAGING.bat](STAGING.bat). Lần đầu script tự tải Python và thư viện nếu thiếu. Dữ liệu nằm riêng ở `data\staging.db`, nhật ký ở `logs\staging`.

Git không chứa thư mục CDN của game: đặt thư mục CDN đã giải nén cạnh thư mục dự án trước khi chạy.


## Gửi thư GM

Chạy `CHAY_WARTUNE.bat` rồi mở **Quản trị GM** trên portal. Cửa sổ chạy Wartune hiển thị địa chỉ `/admin` và mã GM dùng trong lần chạy đó.

Chọn một nhân vật đã tạo trong game, nhập thư và chọn quà. Có thể gửi Vàng, Kim cương và Kim cương khóa. Mở **Sổ vật phẩm** để duyệt hoặc tìm theo tên rồi chọn quà đính kèm. Mỗi thư có tối đa 5 ô đính kèm. Người chơi lấy quà từ hộp thư trong game.

## Tiếng Việt

Tệp `.bat` chọn `WARTUNE_LANGUAGE=vi` cho nội dung do máy chủ tạo, gồm thông báo đăng nhập, sự kiện, hội thoại NPC, thư hệ thống, ưu đãi cửa hàng và các thông báo trong trận hoặc khi nhận thưởng. Tên và mô tả trong túi đồ, bảng kỹ năng và giao diện Flash cần bản dịch tương ứng trong `tempinfos.xml`, `language.txt` hoặc các tệp khác của máy khách. Khi đổi ngôn ngữ trên một máy khách đã chạy, hãy làm mới bộ nhớ đệm sự kiện nếu còn thấy tiêu đề cũ.

Máy chủ đọc cấu hình từ các biến `WARTUNE_*` và tệp `.env` ở thư mục dự án. Danh sách cấu hình chi tiết nằm trong [tài liệu cấu hình](docs/configuracao.md).

## Lệnh thủ công và kiểm thử

```powershell
uv sync --locked
uv run wartune-server templates update   # Tải và nhập dữ liệu mẫu đã cấu hình vào cơ sở dữ liệu
uv run wartune-server run
uv run pytest
uv run ruff check src tests
uv run mypy src
```

Xem [mục lục tài liệu kỹ thuật](docs/README.md).
