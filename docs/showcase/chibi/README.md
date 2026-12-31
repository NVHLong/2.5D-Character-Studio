# Từ một PNG đến chuyển động Idle trong Godot | 2.5D Character Studio

[English](SHOWCASE_EN.md)

Khi nhân vật nhấc tay, cây trượng có giữ được hình dạng không? Và chiếc áo có bị kéo theo không?

Mình thử trả lời bằng một nhân vật chibi đeo kính, quàng khăn và cầm trượng. Mình đưa vào Studio [một PNG trong suốt](input.png). Mọi bộ phận đã gộp thành một ảnh. Studio không được đọc các lớp vẽ, mặt nạ hay bộ xương đã dùng để tạo nhân vật.

![Bên trái dựng thủ công, bên phải Studio xử lý từ một PNG](comparison.gif)

**Hãy nhìn vào bàn tay cầm trượng và đuôi khăn.** Bên trái là bản dựng thủ công để đối chiếu. Bên phải là bản Chibi Lab. Cây trượng xoay theo tay, khăn chuyển động trễ hơn thân người và hai chân đứng yên. Hai bản dùng cùng thời lượng để dễ quan sát.

## Studio đã làm gì?

Bộ nhận diện người của bản 0.3.0 không tìm được tư thế đáng tin cậy với tỷ lệ đầu lớn và chân ngắn. Mình thử một cách khác trong bản phát triển. Chibi Lab tìm các vùng màu ngăn bởi nét vẽ, ước lượng trục đầu và thân, rồi dò cán trượng dài ở bên phải ảnh.

Từ đó Studio tách 14 lớp, đặt điểm xoay và gắn các lớp thành một hệ xương 2D. Chuyển động Idle dùng quy luật có sẵn cho nhịp thở, độ nghiêng đầu và độ trễ của vải. Studio dựng 48 khung trên CPU rồi phát trong Godot.

## Từ ảnh đầu vào đến 14 lớp

<img src="input.png" width="360" alt="Ảnh chibi đầu vào trên nền trong suốt">

Mỗi ô bên dưới phóng to một lớp để dễ kiểm tra. Hãy nhìn ô 08. Khoảng trống giữa cán trượng là nơi găng tay che khuất. Lớp trượng chỉ chứa những pixel nhìn thấy trong ảnh đầu vào.

![14 lớp PNG tách tự động, kèm tên và số pixel](layers-board.png)

[Tải từng lớp PNG](layers/) · [Xem dữ liệu xương](rig.json)

## Vì sao cây trượng theo tay mà vẫn thẳng?

Trong sơ đồ, chấm cam là điểm xoay, nét xanh là xương và đường đứt chỉ quan hệ cha con. Găng tay phải và trượng cùng gắn vào tay áo phải, dùng chung điểm cầm. Hai ủng có điểm neo riêng nên vẫn đứng yên khi thân chuyển động.

![Sơ đồ khung xương và quan hệ giữa 14 lớp](rig-board.png)

## Xem trong Godot

Ở khung 19/48, bên trái là ảnh tĩnh và bên phải là tư thế Idle có bật khung xương. Studio phát các khung hình đã dựng trên CPU.

![Chibi Lab trong Studio ở khung 19](studio.png)

![Idle tự động](idle.gif)

## Điều mình muốn cải thiện

Mình đã điều chỉnh các quy tắc trên chính hình này sau khi thấy cán trượng kéo theo một mẩu viền áo. Đây là thử nghiệm trên một nhân vật. Những chỗ tiếp xúc giữa tay áo, găng tay và thân vẫn có thể lộ đường nối. Mắt chưa chớp và phần hoa văn bị che vẫn chưa thể phục dựng chính xác.

Chibi Lab hiện có trong mã nguồn phát triển, chưa có trong ZIP Windows 0.3.0. Để thử mẫu này trong workspace đã cài môi trường dự án, mở RUN_STUDIO.bat → M2 · Preview → Chibi Lab rồi chọn input.png.

**Bạn thấy chi tiết nào làm lộ cảm giác nhân vật đang được ghép từ nhiều mảnh nhất?** Mình muốn nghe nhận xét về tay cầm trượng, mép áo và nhịp chuyển động. Nếu bạn có nhân vật chibi tự vẽ với tỷ lệ khác, mình cũng rất muốn biết dạng nào nên được thử tiếp.

## Những ảnh khác đã dùng trong Studio

Năm nhân vật bên dưới thuộc các bài thử trước về tay bắt chéo, vải, giáp và vũ khí. Chúng không tham gia vào lần dựng Chibi này.

![Năm mẫu nhân vật đã thử trong Studio](gallery/characters.png)

[Front](gallery/front.png) · [Armor](gallery/armor.png) · [Cape](gallery/cape.png) · [Crossed](gallery/crossed.png) · [Spear](gallery/spear.png) · [Ảnh ghép gốc](gallery/sheet.png)

<details>
<summary>Xem A-pose, bốn góc nhìn và giao diện Studio qua các phiên bản</summary>

### Front · A-pose

![Front A-pose](gallery/front_apose.png)

### Front · Bốn góc nhìn

![Front turnaround](gallery/front_turnaround_4views.png)

### Studio 0.1 · So sánh trước và sau khi phục dựng

![Studio 0.1](gallery/studio.png)

### Studio 0.3 · Kiểm tra chuyển động và khung xương

![Studio 0.3](gallery/mesh.png)

</details>
