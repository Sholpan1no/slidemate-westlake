import { useState } from 'preact/hooks';

const inline = text => (text || '').replace(/\s+/g, ' ').trim();

function readSlide(page, route) {
  const index = route?.includes(page) ? route.indexOf(page) : page - 1;
  const slide = document.querySelectorAll('#deck > .slide')[index];
  if (!slide) return {};
  const title = slide.dataset.title || '';
  const transcript = slide.querySelector('.source-transcript');
  const lines = transcript ? transcript.textContent.split('\n') :
    Array.from(slide.querySelectorAll('.slide-body p, .slide-body li, .course-formula, .slide-body pre'), node => node.textContent);
  while (lines.length && (!inline(lines[0]) || inline(lines[0]) === inline(title))) lines.shift();
  return { title, text: inline(lines.join(' ')), image: slide.querySelector('.source-page-image')?.src };
}

// Retain the slide's notation and mark only passages cited by this question.
function passage(text, quotes) {
  const ranges = [];
  const extras = [];
  for (const quote of new Set(quotes.map(inline).filter(Boolean))) {
    const start = text.indexOf(quote);
    if (start < 0) extras.push(quote);
    else ranges.push([start, start + quote.length]);
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const parts = [];
  let cursor = 0;
  for (const [start, end] of ranges) {
    if (end <= cursor) continue;
    if (start > cursor) parts.push(text.slice(cursor, start));
    parts.push(<mark>{text.slice(Math.max(start, cursor), end)}</mark>);
    cursor = end;
  }
  parts.push(text.slice(cursor));
  return { parts, extras };
}

export function Source({ session, route, onOpenSlide }) {
  const evidence = session.sourceEvidence || [];
  const pages = [...new Set([...evidence.map(item => item.page), session.page].filter(Boolean))];
  const [index, setIndex] = useState(0);
  const page = pages[index];
  const slide = readSlide(page, route);
  const quotes = evidence.filter(item => item.page === page).map(item => item.quote);
  const { parts, extras } = passage(slide.text || '', quotes);
  return (
    <section class="sm-card sm-source" aria-label="Question source">
      <div class="sm-source-nav">
        <button type="button" class="sm-kicker sm-text-button" onClick={() => onOpenSlide(page)}
                title="Open original slide">Source · Slide {page}</button>
        {pages.length > 1 && <div class="sm-source-pages" aria-label="Cited slides">
          {pages.map((number, i) => <button key={number} type="button" aria-label={'Show cited slide ' + number}
            aria-pressed={i === index} onClick={() => setIndex(i)}>{number}</button>)}
        </div>}
      </div>
      <div key={page} class="sm-slide">
        <h3>{slide.title || session.title}</h3>
        {slide.text && <p>{parts}</p>}
        {!slide.text && slide.image && <img src={slide.image} alt={'Original slide ' + page} />}
        {extras.map(quote => <p key={quote}><mark>{quote}</mark></p>)}
        {!slide.text && !slide.image && !quotes.length && <button class="sm-link" onClick={() => onOpenSlide(page)}>View original slide</button>}
      </div>
      {evidence.length > 0 && <span class="sm-verified">✓ Instructor verified against slides</span>}
      {quotes.length > 0 && <p class="sm-caption">Highlights show the evidence the question was grounded in.</p>}
    </section>
  );
}
