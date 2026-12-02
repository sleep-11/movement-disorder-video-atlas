(function () {
  "use strict";

  var list = document.getElementById("neuro-image-list");
  var images = window.VIDEO_LIBRARY && window.VIDEO_LIBRARY.images;
  if (!Array.isArray(images) || images.length === 0) {
    list.firstElementChild.textContent = "暂时无法加载图片目录。";
    return;
  }

  var items = images.map(function (entry) {
    var item = document.createElement("li");
    var link = document.createElement("a");
    link.href = entry.src;
    var image = document.createElement("img");
    image.src = entry.src;
    image.alt = "";
    image.width = entry.width;
    image.height = entry.height;
    image.loading = "lazy";
    image.decoding = "async";
    var label = document.createElement("span");
    label.textContent = entry.title;
    link.append(image, label);
    item.appendChild(link);
    return item;
  });

  list.replaceChildren.apply(list, items);
})();
