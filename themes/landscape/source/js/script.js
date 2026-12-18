(function($){
  const dialog = document.querySelector('#search-form-wrap');
  const input = dialog.querySelector('input');
  const results = dialog.querySelector('#search-results');
  const status = dialog.querySelector('#search-status');
  let index;

  function search(){
    if (!index) return;
    const query = input.value.trim().toLowerCase();
    const terms = query.split(/\s+/);
    const matches = index.filter(entry => terms.every(term => entry.key.includes(term)));
    status.textContent = !query ? '最近更新' : matches.length ? `找到 ${matches.length} 篇笔记` : '没有找到笔记，请更换关键词';
    results.replaceChildren();
    for (const entry of matches.slice(0, query ? matches.length : 5)) {
      const item = document.createElement('li');
      const link = document.createElement('a');
      const category = document.createElement('small');
      link.href = entry.path;
      link.textContent = entry.title;
      category.textContent = entry.category;
      link.append(category);
      item.append(link);
      results.append(item);
    }
    results.scrollTop = 0;
  }

  async function openSearch(){
    dialog.showModal();
    input.select();
    if (!index) {
      status.textContent = '正在加载笔记…';
      try {
        const response = await fetch(dialog.dataset.index);
        if (!response.ok) throw new Error('Index unavailable');
        const entries = await response.json();
        index = entries.filter(entry => new URL(entry.path, location.href).origin === location.origin)
          .map(entry => ({ ...entry, key: `${entry.title} ${entry.category}`.toLowerCase() }));
      } catch {
        status.textContent = '索引加载失败，请重新打开搜索或使用 Archives 浏览。';
      }
    }
    search();
  }

  $('.nav-search-btn').on('click', openSearch);
  $('.search-close').on('click', () => dialog.close());
  dialog.addEventListener('click', e => { if (e.target === dialog) dialog.close(); });
  dialog.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !e.isComposing) {
      e.preventDefault();
      dialog.close();
    }
  });
  input.addEventListener('input', search);
  dialog.querySelector('form').addEventListener('submit', e => {
    e.preventDefault();
    results.querySelector('a')?.click();
  });
  document.addEventListener('keydown', e => {
    if (e.key !== '/' || dialog.open || e.metaKey || e.ctrlKey || e.altKey || e.target.isContentEditable ||
        e.target.matches('input,textarea,select')) return;
    e.preventDefault();
    setMobileNav(false);
    openSearch();
  });
  window.addEventListener('pagehide', () => dialog.close());

  $('.article-share-link').on('click', async function(){
    const url = location.origin + location.pathname;
    try {
      await navigator.clipboard.writeText(url);
      this.textContent = '链接已复制';
      setTimeout(() => { this.textContent = '复制文章链接'; }, 2000);
    } catch {
      window.prompt('请复制文章链接', url);
    }
  });

  // Keep parent categories navigable and all children usable without JavaScript.
  $('.widget .category-list-child').each(function(i){
    const link = this.parentNode.querySelector('a');
    const toggle = document.createElement('button');
    this.id = 'category-children-' + i;
    this.hidden = !Array.from(this.querySelectorAll('a')).some(a => location.pathname.startsWith(a.pathname));
    toggle.className = 'category-toggle';
    toggle.type = 'button';
    toggle.setAttribute('aria-controls', this.id);
    toggle.setAttribute('aria-label', link.textContent + ' 子分类');
    toggle.setAttribute('aria-expanded', String(!this.hidden));
    toggle.addEventListener('click', () => {
      this.hidden = !this.hidden;
      toggle.setAttribute('aria-expanded', String(!this.hidden));
    });
    this.before(toggle);
  });

  // Caption
  $('.article-entry').each(function(i){
    $(this).find('img').each(function(){
      if (!this.getAttribute('src') || $(this).closest('a').length) return;

      const alt = this.alt.trim();
      if (alt && !/^(图示|image|图片)$/i.test(alt)) $(this).after($('<span class="caption">').text(alt));

      $(this).wrap($('<a>').attr({ href: this.src, 'data-fancybox': 'gallery', 'aria-label': alt || '放大图片' }));
    });

    $(this).find('.fancybox').each(function(){
      $(this).attr('rel', 'article' + i);
    });
  });

  if ($.fancybox){
    $('.fancybox').fancybox();
  }

  // Mobile nav
  var $container = $('#container'),
    $navToggle = $('#main-nav-toggle'),
    mobileViewport = window.matchMedia('(max-width: 479px)');

  var setMobileNav = function(open){
    open = open && mobileViewport.matches;
    $container.toggleClass('mobile-nav-on', open);
    $navToggle.attr('aria-expanded', String(open));
  };

  $navToggle.on('click', function(e){
    e.stopPropagation();
    setMobileNav(!$container.hasClass('mobile-nav-on'));
  });

  $('#wrap').on('click', function(){
    setMobileNav(false);
  });

  $('#mobile-nav a').on('click', function(){
    setMobileNav(false);
  });

  $(document).on('keydown', function(e){
    if (e.key === 'Escape' && $container.hasClass('mobile-nav-on')){
      setMobileNav(false);
      $navToggle.trigger('focus');
    }
  });

  $(window).on('resize pageshow', function(){
    if (!mobileViewport.matches) setMobileNav(false);
  });
})(jQuery);