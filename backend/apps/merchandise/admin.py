from django.contrib import admin
from .models import (
    MerchandiseCategory,
    MerchandiseProduct,
    MerchandiseProductImage,
    MerchandiseProductVariant,
    MerchandiseStockMovement,
)

admin.site.register(MerchandiseCategory)
admin.site.register(MerchandiseProduct)
admin.site.register(MerchandiseProductImage)
admin.site.register(MerchandiseProductVariant)
admin.site.register(MerchandiseStockMovement)
