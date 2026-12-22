"""Install three reproducible, explicitly labeled examples; never overwrite user books."""
import json
from .config import Settings
from .demo import THEMES, demo_story
from .models import BookSettings
from .store import Store, now
from .providers import PROMPT_VERSIONS
from .service import refresh_provenance


def seed_examples():
    config=Settings.from_env()
    store=Store(config.data_dir, recover_interrupted=False)
    for theme in THEMES:
        slug=THEMES[theme]['asset']
        ident=f'example-{slug}'
        if store.get('books',ident):
            continue
        settings=BookSettings(name='芽芽',age=6,interest='画画',theme=theme,
                              moral='勇敢尝试，也记得关心和帮助伙伴',style='水彩童话',page_count=4)
        story=demo_story(settings)
        for page in story['pages']:
            # Distinct forest sample pages, otherwise use a theme reference picture.
            picture=config.root/'web'/'assets'/f'{slug}-{page["id"]}.png'
            if picture.exists():
                page['image_url']=f'/static/assets/{picture.name}'
            page['image_source']='preset-ai-illustration'
            audio=config.root/'web'/'assets'/'audio'/f'{slug}-{page["id"]}.mp3'
            # The revised four-page forest story introduces the hedgehog before
            # the concert; retain legacy audio for already-saved old stories.
            if slug=='forest' and page['id']==3:
                updated_audio=audio.with_name('forest-3-v2.mp3')
                if updated_audio.exists():audio=updated_audio
            if audio.exists():
                page['audio_url']=f'/static/assets/audio/{audio.name}'
                page['audio_source']='local-windows'
        book={**story,'id':ident,'created_at':now(),'updated_at':now(),'mode':'demo',
              'status':'ready','settings':settings.model_dump(), 'moral':settings.moral,
              'metrics':{'duration_seconds':0,'api_calls':0,'cache_hits':0},'revision':1,
              'warnings':['预置模板示例；插画预先由AI制作，配音由Windows本地音色制作，未调用实时生成模型。'],
              'prompt_versions':{'demo':PROMPT_VERSIONS['demo']}}
        store.put('books',ident,refresh_provenance(book))
        store.log(ident,'sample','预置示例：模板文本、预先生成的AI插画；音频如有，使用Windows本地语音合成。不是实时模型生成。')
    return store


if __name__=='__main__':
    repository=seed_examples()
    print(f'Library ready: {len(repository.list_books())} books.')
