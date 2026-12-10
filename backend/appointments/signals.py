import logging

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Appointment, Barbershop, BarberHour, BusinessHour, Membership, Service


logger = logging.getLogger(__name__)


def clear_public_shop_cache(barbershop_id):
    if not barbershop_id:
        return
    slug = Barbershop.objects.filter(pk=barbershop_id).values_list("slug", flat=True).first()
    if slug:
        try:
            cache.delete(f"public-shop:v1:{slug}")
        except Exception:
            logger.exception("Não foi possível invalidar o cache público da loja %s", slug)


@receiver([post_save, post_delete], sender=Barbershop)
def invalidate_barbershop(sender, instance, **kwargs):
    try:
        cache.delete(f"public-shop:v1:{instance.slug}")
    except Exception:
        logger.exception("Não foi possível invalidar o cache público da loja %s", instance.slug)


@receiver([post_save, post_delete], sender=Service)
@receiver([post_save, post_delete], sender=Appointment)
@receiver([post_save, post_delete], sender=Membership)
@receiver([post_save, post_delete], sender=BusinessHour)
def invalidate_shop_data(sender, instance, **kwargs):
    clear_public_shop_cache(getattr(instance, "barbershop_id", None))
    membership_id = getattr(instance, "membership_id", None)
    if membership_id:
        shop_id = Membership.objects.filter(pk=membership_id).values_list("barbershop_id", flat=True).first()
        clear_public_shop_cache(shop_id)


@receiver([post_save, post_delete], sender=BarberHour)
def invalidate_barber_hours(sender, instance, **kwargs):
    shop_id = Membership.objects.filter(pk=instance.membership_id).values_list("barbershop_id", flat=True).first()
    clear_public_shop_cache(shop_id)
