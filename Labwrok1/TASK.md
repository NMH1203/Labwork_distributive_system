# Practical Work 1: TCP File transfer
Nguồn: 2. intro.md.pdf (slide 49-51)

## Mục tiêu
Truyền file 1-1 qua TCP/IP bằng CLI, dựa trên hệ thống chat được cung cấp.
- Một server, một client, dùng socket.

## Báo cáo LaTeX: `01.tcp.file.transfer.tex`
- Thiết kế giao thức (có hình)
- Tổ chức hệ thống (có hình)
- Cách cài đặt truyền file (code snippet)
- Ai làm gì

## Gợi ý (slide spoiler)
Luồng: socket → bind → listen → accept (server); socket → connect (client); read/write; close.
API: socket(), setsockopt(), bind(), gethostbyname(), listen(), connect(), accept(), send(), recv().

## Yêu cầu chung (course intro)
- Chương trình C/C++/Java, biên dịch được trên Linux/Mac.
- Tự viết code, không copy-paste.
- Code tổ chức tốt; commit message rõ ràng.
- Làm theo nhóm, song song; push báo cáo lên repo GitHub đã fork.